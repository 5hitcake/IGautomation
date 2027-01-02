"""Fadenbild-Reel automatisch erstellen: Motiv waehlen -> Vorlage erzeugen -> Video rendern ->
Vorschau per Telegram (Freigabe) -> next_post.json fuer publish.py.

Motive (content/string_art/motifs.json), gewichtet gemischt:
  trending   was gerade gefragt ist: meistgelesene Wikipedia-Artikel (de + en) von gestern,
             per KI auf geeignete Motive gefiltert (Personen der Popkultur, Figuren, Tiere, Bauwerke)
  superhero  Marvel / DC / Star Wars - realistisch statt Comic
  game       GTA 6
  animal, icon, building   Tiere, Ikonen (Kunst, Geschichte), Bauwerke
  illusion   Wurmloch / 3D-Kugel (ohne Vorlage, aus Kreis-Sehnen)

Die Vorlage wird als kontrastreiches Schwarz-Weiss-Portraet vor hellem Studio-Hintergrund erzeugt
(Pollinations FLUX, Ersatz Cloudflare FLUX-2 Klein) - so wird das Fadenbild am deutlichsten.

Nutzung:
  python scripts/string_post.py --target 11:07            (Termin UTC; Freigabe bis dahin)
  python scripts/string_post.py --wait-minutes 15
  python scripts/string_post.py --preview                 (nur rendern, nie posten, Log unveraendert)
  python scripts/string_post.py --preview --motif batman
  python scripts/string_post.py --preview --kind trending
"""

import argparse
import base64
import io
import json
import os
import random
import re
import secrets
import sys
import urllib.parse
from datetime import date, datetime, timedelta, timezone

import numpy as np
import requests
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import string_art as sa  # noqa: E402

ROOT = sa.ROOT
CONFIG = os.path.join(ROOT, "content", "string_art", "motifs.json")
LOG = os.path.join(ROOT, "string_art_posted_log.json")
OUT = os.path.join(ROOT, "assets", "string_art", "out")
# Fertiges Reel aus einem frueheren Vorschau-Lauf, das beim naechsten Termin gepostet werden soll
# (z. B. "Yoda ist super geworden"). Der Workflow holt das Video aus den Artifacts dieses Laufs.
READY = os.path.join(ROOT, "assets", "string_art", "queue", "ready.json")
MEDIA_BRANCH = "string-art-media"
MAX_REROLLS = 3
# Rätsel ("Who is it?") nur bei Personen; trending = Person (Tiere/Bauwerke haben eigene Kinds)
RIDDLE_KINDS = ("superhero", "game", "icon", "trending")
# Nicht erkennbare Motive (Qualitaetscheck) kosten nur 1-2 Minuten: so viele weitere Versuche,
# bevor der Termin ausfaellt (24.12.: 4 Fehlschlaege in Folge -> Muster als Ersatz, falsch)
MAX_QUALITY_FAILS = 8
QUALITY_TIME_RESERVE = timedelta(minutes=15)  # danach keine neuen Versuche mehr
NO_REPEAT_DAYS = 30
UA = {"User-Agent": "IGautomation-stringart/1.0 (GitHub Actions)"}

# Fadenbilder brauchen Tiefe (Licht und Schatten auf einer 3D-Form). Flache 2D-/Comic-Bilder
# werden zu unerkennbaren Flecken (Sonic 11.12.) -> immer fotorealistisch und plastisch verlangen.
# Vorlagen-Stil = Stand 4.-10.12. (Iron Man, Husky, Marilyn, Darth Vader, Tiger - vom Nutzer als
# "perfekt" markiert): dramatisches Seitenlicht, tiefe Schatten, Gesicht fuellt das Bild. Die spaeteren
# Zusaetze ("3D depth"/"light and shadow modelling" 11.12., "bright even light" + Kontrastfilter 12.12.)
# machten die Bilder schlechter und sind wieder raus. Nicht ohne Vergleich mit diesen Vorbildern aendern.
PORTRAIT_PROMPT = (
    "{subject}, photorealistic cinematic close-up portrait, head and shoulders, the face fills most of "
    "the frame and is centered, dramatic high-contrast black and white photograph, strong soft key light "
    "from the side, deep shadows, crisp details, plain pure white seamless studio background, no text"
)
SUPERHERO_PROMPT = (
    "realistic live-action movie still of {subject}, photorealistic close-up portrait, head and shoulders "
    "centered and filling most of the frame, dramatic high-contrast black and white photograph, strong key "
    "light, deep shadows, crisp details, plain pure white seamless studio background, no text, no logo"
)
ANIMAL_PROMPT = (
    "{subject}, photorealistic close-up wildlife portrait, the head fills most of the frame and is centered, "
    "dramatic high-contrast black and white photograph, crisp fur details, plain pure white background"
)
BUILDING_PROMPT = (
    "{subject}, dramatic high-contrast black and white photograph, centered, crisp architectural details, "
    "plain bright white overcast sky, nothing else in the picture"
)


# =========================================================================== Motivwahl


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def recent_posts(log, days, now=None):
    cut = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    out = set()
    for e in log.get("posts", []):
        try:
            if datetime.fromisoformat(e["date"]) >= cut:
                out.add(e["id"])
        except (KeyError, ValueError):
            continue
    return out


def recent_ids(log, days=NO_REPEAT_DAYS):
    """Gesperrte Motive: alles jemals Gepostete (nie doppelt) + in den letzten `days` Tagen
    Abgelehnte/Aussortierte."""
    cut = datetime.now(timezone.utc) - timedelta(days=days)
    out = {e["id"] for e in log.get("posts", []) if "id" in e}
    for e in log.get("skipped", []):
        try:
            if datetime.fromisoformat(e["date"]) >= cut:
                out.add(e["id"])
        except (KeyError, ValueError):
            continue
    return out


def cf_chat(prompt):
    """KI-Text: Cloudflare Workers AI, bei Fehler/erschoepftem Kontingent Pollinations."""
    try:
        return _cf_chat(prompt)
    except Exception as e:  # noqa: BLE001
        print(f"Cloudflare-Text nicht verfuegbar ({e}) - Pollinations als Ersatz.")
    token = os.environ.get("POLLI_TOKEN", "").strip()
    last = None
    for model in ("openai", "mistral"):
        try:
            r = requests.post("https://gen.pollinations.ai/v1/chat/completions", timeout=120,
                              headers={"Authorization": f"Bearer {token}"} if token else {},
                              json={"model": model, "messages": [{"role": "user", "content": prompt}],
                                    "temperature": 0.3})
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"Kein KI-Text verfuegbar: {last}")


def _cf_chat(prompt):
    acc, tok = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN")
    if not acc or not tok:
        raise RuntimeError("Cloudflare-Zugang fehlt")
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    resp = requests.post(url, headers={"Authorization": f"Bearer {tok}"}, timeout=120,
                         json={"messages": [{"role": "user", "content": prompt}], "max_tokens": 1500,
                               "temperature": 0.3})
    resp.raise_for_status()
    res = resp.json().get("result", {})
    out = res.get("response")
    return json.dumps(out) if isinstance(out, (dict, list)) else (out or "")


TREND_PROMPT = """Here are yesterday's most viewed Wikipedia articles:
{titles}

Pick up to 4 that would make a striking black-and-white string-art PORTRAIT for Instagram and that
people currently care about. Allowed: actors, musicians, athletes, other pop-culture celebrities,
fictional characters that exist in a photorealistic live-action or 3D movie version, animals,
famous landmarks.
NOT allowed: politicians, people known for crimes, victims, people in the news because of death,
illness or scandal, minors, private persons, events, lists, countries, abstract topics, and
characters that only exist as flat 2D cartoons, anime or comic drawings (string art needs real
depth, light and shadow - flat drawings turn into unrecognisable blobs).
For real people a real photo is used as the template, so well-known faces are fine. For characters,
animals and landmarks prefer ONE instantly recognisable graphic feature that survives in black thread
(a mask, helmet, hat, famous silhouette, striking face paint or markings).
For each pick give a short English visual description of the subject's typical look (hair, beard,
glasses, costume...) without inventing details you are unsure about. For characters ALWAYS describe
the photorealistic live-action / 3D movie version (e.g. Sonic as in the live-action Sonic movies with
realistic fur and 3D shading), never the 2D cartoon look.
Answer ONLY with JSON: {{"picks": [{{"title": "...", "kind": "person|character|animal|building",
"subject_en": "...", "title_en": "..."}}]}}"""


def trending_motifs(avoid):
    titles, lang_of = [], {}
    day = datetime.now(timezone.utc) - timedelta(days=1)
    for lang in ("en", "de"):
        url = (f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/{lang}.wikipedia/all-access/"
               f"{day:%Y/%m/%d}")
        try:
            r = requests.get(url, headers=UA, timeout=30)
            r.raise_for_status()
            arts = r.json()["items"][0]["articles"]
        except Exception as e:  # noqa: BLE001
            print(f"Trends ({lang}) nicht abrufbar: {e}")
            continue
        skip = re.compile(
            r"^(Spezial|Special|Wikipedia|Datei|File|Hauptseite|Main_Page|Portal|Liste|List_of)", re.I)
        new = [a["article"].replace("_", " ") for a in arts[:60] if not skip.match(a["article"])]
        titles += new
        for t in new:
            lang_of.setdefault(t, lang)
    if not titles:
        return []
    try:
        answer = cf_chat(TREND_PROMPT.format(titles="\n".join(titles)))
        data = json.loads(re.search(r"\{.*\}", answer, re.S).group(0))
    except Exception as e:  # noqa: BLE001
        print(f"Trend-Auswahl per KI fehlgeschlagen: {e}")
        return []
    out = []
    for p in data.get("picks", []):
        mid = "trend_" + re.sub(r"[^a-z0-9]+", "_", p.get("title", "").lower()).strip("_")
        kind = {"animal": "animal", "building": "building", "character": "superhero"}.get(
            p.get("kind"), "trending")
        if not p.get("subject_en") or mid in avoid:
            continue
        title = p.get("title_en") or p["title"]
        # Name MUSS in die Bildbeschreibung: vorher ging nur das Aussehen an die Bild-KI ->
        # am 6.12. ein beliebiger glatzkoepfiger Mann unter dem Titel "Dwayne Johnson"
        subject = p["subject_en"] if kind in ("animal", "building") else f"{title}, {p['subject_en']}"
        motif = {"id": mid, "kind": kind, "trend": True, "title": title,
                 "subject": subject, "tags": [re.sub(r"\W+", "", p["title"].lower())]}
        if kind == "trending":  # echte Person: Wikipedia-Foto als Vorlage (Bild-KI trifft Gesichter nicht)
            motif.update(wiki=p["title"], wiki_lang=lang_of.get(p["title"], "en"))
        out.append(motif)
    return out


PATTERNS_PER_WEEK = 3      # Von Hand (ohne Termin): Muster hoechstens so oft in 7 Tagen ...
PATTERN_GAP_DAYS = 2       # ... und nicht kurz hintereinander
# Seit 19.12.: eigener Muster-Termin jeden Abend (22:07 UTC, slot "pattern"). Mittags und abends
# (Quiz) kommen deshalb keine Muster mehr; frueher ersetzte alle 3 Tage ein Muster das Mittags-Reel.
PATTERN_FRESH_DAYS = 21    # Muster duerfen wiederkommen, zuerst die am laengsten nicht gezeigten


def pattern_allowed(log, illusion_ids=(), now=None):
    """Muster nur ab und zu (Ziel 2-3x pro Woche): Obergrenze je Woche + Mindestabstand."""
    now = now or datetime.now(timezone.utc)
    dates = []
    for e in log.get("posts", []):
        if e.get("kind") == "illusion" or e.get("id") in illusion_ids:
            try:
                dates.append(datetime.fromisoformat(e["date"]))
            except (KeyError, ValueError):
                continue
    week = [d for d in dates if d >= now - timedelta(days=7)]
    recent = [d for d in dates if d >= now - timedelta(days=PATTERN_GAP_DAYS)]
    return len(week) < PATTERNS_PER_WEEK and not recent


def _easter(year):
    """Ostersonntag (gregorianisch, Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month = (h + l_ - 7 * m + 114) // 31
    return date(year, month, (h + l_ - 7 * m + 114) % 31 + 1)


def _nth_weekday(year, month, weekday, n):
    """n-ter Wochentag (0=Mo) im Monat."""
    d = date(year, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def occasion_dates(year):
    """Westliche Feiertage/Anlaesse eines Jahres -> {Schluessel: Datum}. Jedes Jahr neu berechnet."""
    easter = _easter(year)
    xmas = date(year, 12, 25)
    advent4 = xmas - timedelta(days=(xmas.weekday() + 1) % 7 or 7)  # letzter Sonntag vor dem 25.12.
    return {
        "new_year": date(year, 1, 1), "valentines": date(year, 2, 14),
        "carnival": easter - timedelta(days=48), "st_patricks": date(year, 3, 17), "easter": easter,
        "star_wars_day": date(year, 5, 4), "mothers_day": _nth_weekday(year, 5, 6, 2),
        "halloween": date(year, 10, 31), "thanksgiving": _nth_weekday(year, 11, 3, 4),
        "advent1": advent4 - timedelta(weeks=3), "advent2": advent4 - timedelta(weeks=2),
        "advent3": advent4 - timedelta(weeks=1), "advent4": advent4,
        "nikolaus": date(year, 12, 6),  # nach den Adventen: faellt er auf einen Advent, gewinnt der Advent
        "christmas_eve": date(year, 12, 24), "christmas": xmas, "new_years_eve": date(year, 12, 31),
    }


SEASON_REPEAT_DAYS = 300  # Feiertags-Motive duerfen im naechsten Jahr wiederkommen


def special_for(cfg, slot, log, now=None):
    """Sonder-Termine (motifs.json -> specials, z. B. Advent/Weihnachten).
    mittags/Muster-Termin: Motiv fuer heute; abends: Motiv fuer MORGEN Abend (wird heute eingereiht und als
    Raetsel-Story gezeigt, Aufloesung morgen Abend). -> Motiv mit 'special'-Infos oder None."""
    now = now or datetime.now(timezone.utc)
    target = (now + timedelta(days=1 if slot == "evening" else 0)).date()
    entry = cfg.get("specials", {}).get(target.isoformat())  # feste Termine haben Vorrang
    if not entry:
        key = next((k for k, d in occasion_dates(target.year).items() if d == target), None)
        entry = cfg.get("occasions", {}).get(key) if key else None
    if not entry or slot not in ("noon", "evening", "pattern") or not entry.get(slot):
        return None
    m = next((x for x in cfg["motifs"] if x["id"] == entry[slot]), None)
    if not m or m["id"] in recent_posts(log, SEASON_REPEAT_DAYS, now):
        return None
    return dict(m, special=entry.get("label", ""), special_tags=entry.get("tags", []))


def pick_pattern(motifs, log, rng, exclude=()):
    """Muster fuer den Muster-Termin: eines der am laengsten nicht gezeigten (nie gezeigte zuerst)."""
    last = {}
    for e in log.get("posts", []):
        last[e.get("id")] = e.get("date", "")
    cands = [m for m in motifs if m["kind"] == "illusion" and m["id"] not in exclude]
    if not cands:
        return None
    cands.sort(key=lambda m: last.get(m["id"], ""))
    return rng.choice(cands[:3])


def pick_motif(cfg, log, rng, kind=None, motif_id=None, exclude=(), slot=None):
    """slot: 'noon' / 'evening' (Quiz): keine Muster, die haben ihren eigenen Termin
    'pattern' (jeden Abend ein Muster) / None (von Hand: Muster ab und zu im Mix)."""
    avoid = recent_ids(log) | set(exclude)
    if motif_id:
        return next(m for m in cfg["motifs"] if m["id"] == motif_id)
    motifs = [m for m in cfg["motifs"] if not m.get("season")]  # Saison-Motive nur als Sonder-Termin
    if slot == "pattern":  # Feiertags-Muster (occasions -> pattern) haben Vorrang
        special = special_for(cfg, slot, log)
        if special and special["id"] not in exclude:
            return special
        m = pick_pattern(motifs, log, rng, exclude)
        if m:
            return m
    if slot in ("noon", "evening"):
        special = special_for(cfg, slot, log)
        if special and special["id"] not in exclude:
            return special
    # Feste Startreihenfolge (bewaehrte Motive), danach der gewichtete Mix
    posted = {e["id"] for e in log.get("posts", [])}
    for qid in cfg.get("start_queue", []):
        if qid not in posted and qid not in exclude:
            return next(m for m in motifs if m["id"] == qid)
    weights = dict(cfg["weights"])
    ill_ids = {m["id"] for m in motifs if m["kind"] == "illusion"}
    if slot in ("noon", "evening") or not pattern_allowed(log, ill_ids):
        weights.pop("illusion", None)
    if slot == "evening":  # Raetsel nur bei Personen (Wunsch 25.12.): Tiere/Bauwerke/Dinge mittags
        weights = {k: w for k, w in weights.items() if k in RIDDLE_KINDS} or weights
    for _ in range(6):
        if not kind and sum(weights.values()) <= 0:
            break  # nur noch Kategorien mit Gewicht 0 uebrig -> Notloesung statt Absturz (31.12.)
        k = kind or rng.choices(list(weights), weights=list(weights.values()))[0]
        if k == "trending":
            cands = trending_motifs(avoid)
            if slot == "evening":
                cands = [m for m in cands if m["kind"] in RIDDLE_KINDS]
        else:
            cands = [m for m in motifs if m["kind"] == k and (m["id"] not in avoid or k == "illusion")]
            if k == "illusion":  # Muster duerfen wiederkommen, aber erst die laenger nicht gezeigten
                fresh = [m for m in cands if m["id"] not in recent_posts(log, PATTERN_FRESH_DAYS)]
                cands = fresh or cands
        if cands:
            return rng.choice(cands[:2] if k == "trending" else cands)
        print(f"Keine freien Motive fuer '{k}' - andere Kategorie.")
        weights.pop(k, None)
        kind = None
        if not weights:
            break
    return least_recent(motifs, log, rng, exclude, slot)


def least_recent(motifs, log, rng, exclude=(), slot=None):
    """Katalog aufgebraucht: das am laengsten nicht gezeigte Motiv statt eines zufaelligen
    (vorher kamen so Yoda, Darth Vader und Gorilla nach wenigen Tagen/Wochen wieder, 31.12.)."""
    last = {}
    for e in log.get("posts", []):
        last[e.get("id")] = max(last.get(e.get("id"), ""), e.get("date", ""))
    blocked = set(exclude) | (recent_ids(log) - {e.get("id") for e in log.get("posts", [])})
    kinds = RIDDLE_KINDS if slot == "evening" else None
    cands = [m for m in motifs if m["kind"] != "illusion" and m["id"] not in blocked
             and (kinds is None or m["kind"] in kinds)]
    cands = cands or [m for m in motifs if m["kind"] != "illusion" and m["id"] not in exclude]
    cands.sort(key=lambda m: last.get(m["id"], ""))
    print("Katalog aufgebraucht - am laengsten nicht gezeigtes Motiv")
    return rng.choice(cands[:3])


# =========================================================================== Vorlage erzeugen


# Zwei Fadenfarben (schwarz + Akzent, z. B. rot): farbige 3D-Vorlage auf schwarzem Grund
TWO_TONE_PROMPT = (
    "{subject}, photorealistic 3D render, centered and filling most of the frame, dramatic studio "
    "lighting with glossy highlights and deep shadows, only deep red and black tones, high contrast, "
    "plain pure black background, no text"
)
OBJECT_PROMPT = (
    "{subject}, photorealistic close-up, the object fills most of the frame and is centered, dramatic "
    "high-contrast black and white photograph, strong soft key light from the side, deep shadows, crisp "
    "details, plain pure white seamless studio background, no text"
)


# Analyse 12.12. (82 Bewertungen): 37x Kritik an den Augen, davon oft "in dark shadow / dark mass".
# Der dramatische Stil der Vorbilder bleibt - nur die Augen bekommen Licht (wie bei klassischem
# Portraetlicht mit Lichtreflex im Auge).
EYES = "both eyes clearly lit with a bright catchlight and in sharp focus"
# Weisse Masken/Gesichter auf weissem Grund haben im Faden keine Kontur (Jack Skellington 4/10, wie
# der Weisskopfseeadler 30.11.) -> fuer diese Motive ("bg": "dark") schwarzer Hintergrund: der Faden
# fuellt den Hintergrund und das helle Gesicht bleibt als klare Silhouette frei.
WHITE_BG = ("plain pure white seamless studio background", "plain pure white background")
DARK_BG = "plain solid black seamless studio background"


def prompt_for(m):
    if m.get("two_tone"):
        return TWO_TONE_PROMPT.format(subject=m["subject"])
    tmpl = {"superhero": SUPERHERO_PROMPT, "game": PORTRAIT_PROMPT, "animal": ANIMAL_PROMPT,
            "building": BUILDING_PROMPT, "object": OBJECT_PROMPT}.get(m["kind"], PORTRAIT_PROMPT)
    p = tmpl.format(subject=m["subject"])
    if m["kind"] not in ("building", "object") and not m.get("mask"):  # Helme/Masken: keine Augen hineinmalen
        p = p.replace(", crisp", f", {EYES}, crisp", 1)
    if m.get("bg") == "dark":
        for w in WHITE_BG:
            p = p.replace(w, DARK_BG)
    return p


def gen_pollinations(prompt, model, seed):
    token = os.environ.get("POLLI_TOKEN", "").strip()
    url = f"https://gen.pollinations.ai/image/{urllib.parse.quote(prompt, safe='')}"
    params = {"model": model, "width": 1024, "height": 1024, "seed": seed, "nologo": "true"}
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    r = requests.get(url, params=params, headers=headers, timeout=240)
    if r.ok and r.headers.get("Content-Type", "").startswith("image/"):
        return r.content
    raise RuntimeError(f"Pollinations {model}: HTTP {r.status_code} {r.text[:150]}")


def gen_cloudflare(prompt, seed):
    acc, tok = os.environ["CLOUDFLARE_ACCOUNT_ID"], os.environ["CLOUDFLARE_API_TOKEN"]
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/flux-2-klein-4b"
    form = {"prompt": prompt, "width": 1024, "height": 1024, "seed": seed}
    files = {k: (None, str(v)) for k, v in form.items()}
    r = requests.post(url, headers={"Authorization": f"Bearer {tok}"}, files=files, timeout=180)
    r.raise_for_status()
    if r.headers.get("content-type", "").startswith("image/"):
        return r.content
    return base64.b64decode(r.json()["result"]["image"])


def make_template(m, path, rng):
    prompt = prompt_for(m)
    seed = rng.randint(1, 2**31 - 1)
    errors = []
    # Pollinations FLUX zuerst: deutlich klarere, kontrastreichere Vorlagen als Cloudflare Klein 4B
    # (Kosten: Bruchteile eines Pollen pro Bild). Cloudflare nur als Ersatz.
    for name, fn in (("pollinations:flux", lambda: gen_pollinations(prompt, "flux", seed)),
                     ("pollinations:z-image",
                      lambda: gen_pollinations(prompt, "tongyi-mai/z-image-turbo", seed)),
                     ("cloudflare:klein", lambda: gen_cloudflare(prompt, seed))):
        try:
            data = fn()
            Image.open(io.BytesIO(data)).convert("RGB").save(path)
            print(f"Vorlage: {name}")
            return name
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: {e}")
            print(f"  {name} fehlgeschlagen: {e}")
    raise RuntimeError("Keine Vorlage erzeugt: " + " | ".join(errors))


# =========================================================================== Video + Text


CROP_SCALE = 0.85  # Ausschnitt wie bei den Vorbildern (4.-10.12.)

DARK_THREAD = (20, 20, 25)
ILLUSION_PALETTES = [
    [(20, 20, 25), (40, 110, 180), (20, 20, 25), (200, 60, 45), (20, 20, 25)],
    [(20, 20, 25), (215, 150, 30), (20, 20, 25), (40, 150, 90), (20, 20, 25)],
    [(30, 30, 60), (120, 60, 160), (30, 30, 60), (220, 80, 120), (20, 20, 25)],
]


def build_spec(m, template, rng):
    import string_figures as sf

    if m["kind"] == "illusion":
        pal = rng.choice(ILLUSION_PALETTES)
        fig = m.get("figure")
        if fig in ("xmas_tree", "heart", "fireworks", "spider_web"):  # Feiertags-Muster
            return sf.CIRCLE_FIGURES[fig](), "circle"
        if fig in ("mandala", "wave", "donut", "square_wormhole", "twin", "hypno", "iris",
                   "tri_twist", "tri_tunnel", "tri_hexagon"):
            # Farbpaar aus der Palette, Richtung/Spiegelung zufaellig -> jedes Mal etwas anders
            c1, c2 = pal[1], pal[3]
            if fig == "mandala" and m.get("colors"):  # feste Farben (z. B. Weihnachten rot/gruen/gold)
                spec = sf.circle_mandala([tuple(c) for c in m["colors"]])
            elif fig == "mandala":
                cols = [DARK_THREAD, (200, 55, 45), (215, 150, 30), (40, 120, 190), (40, 150, 90),
                        (120, 60, 160)]
                k = rng.randrange(1, 6)
                spec = sf.circle_mandala([cols[0]] + cols[1:][k:] + cols[1:][:k])
            else:
                spec = {"wave": lambda: sf.circle_wave(c1, c2, lobes=rng.choice([5, 6, 7, 8])),
                        "square_wormhole": lambda: sf.square_wormhole(
                            c1, c2, flip=rng.choice([(1, 1), (-1, 1), (1, -1), (-1, -1)])),
                        "twin": lambda: sf.circle_twin(c1, c2),
                        "donut": lambda: sf.circle_donut(pal[3], pal[1]),
                        "tri_twist": lambda: sf.tri_twist(c2, (215, 150, 30), c1,
                                                          direction=rng.choice([1, -1])),
                        "tri_tunnel": lambda: sf.tri_tunnel(c2),
                        "tri_hexagon": lambda: sf.tri_hexagon(c1, (215, 150, 30)),
                        "hypno": lambda: sf.circle_hypno(c1, c2, turn=rng.choice([1, -1])),
                        "iris": lambda: sf.circle_iris(c1, c2)}[fig]()
            return spec, spec.get("shape", "circle")
        elif m.get("figure") == "sphere":
            spec = sf.circle_sphere()
            spec["colors"] = [pal[0]] * (len(spec["colors"]) - 3) + [pal[3]] * 3
        else:
            sx, sy = rng.choice([(1, -1), (-1, -1), (1, 1), (-1, 1)])
            layers = [(sx * ox, sy * abs(oy), r, pal[k % len(pal)]) for k, (ox, oy, r, _) in enumerate([
                (0.00, 0.00, 0.62, 0), (0.08, 0.05, 0.48, 0), (0.17, 0.10, 0.35, 0), (0.26, 0.15, 0.23, 0),
                (0.33, 0.19, 0.12, 0)])]
            spec = sf.circle_wormhole(layers=layers)
        return spec, "circle"
    if m.get("two_tone"):  # schwarz + rot (3D-Herz, Rose, Weihnachtsmann, Weihnachtsbaum)
        return sa.style_two_tone(template, accent=tuple(m["two_tone"]), shape="circle", center=(0.5, 0.5),
                                 scale=0.92), "circle"
    # Tiere nur rund: auf dem Quadrat fuellt ein dunkler Tierkoerper zu viel Flaeche (Adler 30.11.)
    shape = "circle" if m["kind"] == "animal" or rng.random() < 0.75 else "square"
    crop = (0.5, 0.5, 0.95) if m["kind"] == "building" else (0.5, 0.45, CROP_SCALE)
    # Wie bei den Vorbildern: Vorlage direkt, ohne Kontrastfilter/Hintergrund-Strafe (12.12. getestet:
    # Gesichter wurden blass, Augen schwach). Nur die Augen werden betont (wie bei den Selfies).
    src, score_weight = emphasize_eyes(template) if m["kind"] != "building" else (template, None)
    spec = sa.style_portrait(src, shape=shape, center=crop[:2], scale=crop[2], preset="ultra",
                             score_weight=score_weight)
    return spec, shape


def emphasize_eyes(template):
    """Augen klar machen (Haupt-Kritik: 'eyes lost in the dark mass'): Gesicht in der Vorlage suchen,
    Augenweiss/Lider aufhellen, Iris/Wimpern dunkel lassen, Augen beim Faden-Auswaehlen staerker
    gewichten. Kein Gesicht gefunden (Maske, Helm, Tier) -> Vorlage unveraendert."""
    import selfie_art as su

    img = Image.open(template).convert("L")
    if img.width != img.height:
        return template, None
    try:
        face = su.find_face(img.convert("RGB"))
    except Exception as e:  # noqa: BLE001 - ohne OpenCV einfach ohne Augen-Betonung
        print(f"Augen-Betonung uebersprungen: {e}")
        return template, None
    if face is None:
        return template, None
    out = os.path.splitext(template)[0] + "_augen.png"
    Image.fromarray(su.eye_detail(np.asarray(img), face)).save(out)
    weight = 1.0 + su.EYE_WEIGHT * su.eye_mask(img.width, face)
    print("Augen betont")
    return out, weight


def caption_for(m, spec, credit=""):
    n_nails, n_threads = len(spec["nails"]), len(spec["segs"])
    hook = rng_choice([
        f"{m['title']} – made from nails and a single thread 🧵",
        f"{n_nails} nails. {n_threads} lines of thread. Can you tell who it is? 👀",
        f"Thread by thread … {m['title']} appears 🧵",
        f"Hard to believe this is just thread. {m['title']} 🔨🧵",
    ])
    if m["kind"] == "illusion":
        hook = rng_choice(["Only straight threads – and your brain still sees 3D 🤯",
                           f"{n_threads} straight lines. Not a single curve. 🌀"])
    # Instagram erlaubt seit Dez. 2025 hoechstens 5 Hashtags: Motiv-Tags zwischen die festen.
    tags = (["#stringart", "#threadart"] + [f"#{t}" for t in m.get("tags", [])][:2]
            + ["#satisfying", "#oddlysatisfying", "#art"])
    from common import support_line

    support = support_line("string_art")
    if m.get("special"):  # eigener Absatz nach dem Hook (die Aufloesung ersetzt nur die erste Zeile)
        hook = f"{hook}\n\n{m['special']}"
        tags = [f"#{t}" for t in m.get("special_tags", [])] + tags  # vorne: nur 5 Hashtags
    return (f"{hook}\n\n{n_nails} nails · {n_threads} lines of thread · calculated line by line.\n\n"
            f"Who or what should I make next? Tell me in the comments 👇\n\n"
            + (f"{support}\n\n" if support else "")
            + (f"{credit}\n\n" if credit else "")
            + " ".join(list(dict.fromkeys(tags))[:5]))


_rng = random.Random()


def rng_choice(xs):
    return _rng.choice(xs)


TEMPLATE_TRIES = 3  # neue Vorlagen je Motiv, wenn der Qualitaetscheck durchfaellt


PHOTO_BLUR = 3.5  # Weichzeichnen echter Fotos (Pixel bei 1024er Vorlage)


def photo_spec(m, rng, workdir):
    """Reale Person: freies Wikipedia-Foto -> freigestellt, Augen betont (wie bei Selfies) ->
    Faeden. -> (template, foto_info, spec, shape) oder None."""
    import selfie_art
    import wiki_photo

    photo = os.path.join(workdir, f"foto_{m['id']}.jpg")
    info = wiki_photo.fetch(m["wiki"], photo, m.get("wiki_lang", "en"))
    if not info:
        return None
    template = os.path.join(workdir, f"vorlage_{m['id']}.png")
    try:
        if not selfie_art.prepare(photo, template, profile_ok=True):
            print(f"Foto {m['title']}: kein Gesicht gefunden")
            return None
        # Pressefotos zeigen jede Falte/Pore - im Faden wird das zu Rauschen (Test 27.12. Stallone,
        # Eastwood): weichzeichnen, damit Augen, Brauen, Nase, Mund als klare Flaechen bleiben
        import cv2
        g = np.asarray(Image.open(template).convert("L"))
        Image.fromarray(cv2.GaussianBlur(g, (0, 0), PHOTO_BLUR)).save(template)
    except Exception as e:  # noqa: BLE001
        print(f"Foto {m['title']} nicht verwendbar: {e}")
        return None
    weight = np.load(os.path.splitext(template)[0] + "_gewicht.npy")
    score = np.load(os.path.splitext(template)[0] + "_bewertung.npy")
    shape = "circle" if rng.random() < 0.75 else "square"
    spec = sa.style_portrait(template, shape=shape, center=(0.5, 0.5), scale=1.0, preset="selfie",
                             bg_penalty=0.08, weight=weight, score_weight=score)
    return template, info, spec, shape


class QualityError(RuntimeError):
    """Motiv ist auch nach neuen Vorlagen nicht erkennbar -> anderes Motiv nehmen."""


def quality_checked_spec(m, rng, workdir, notify=None):
    """Vorlage erzeugen, Faeden berechnen, fertiges Bild von einer Bild-KI pruefen lassen.
    Bei schlechter Bewertung neue Vorlage (anderer Seed). -> (template, source, spec, shape, quality)"""
    import selfie_art
    import string_quality as sq

    if m.get("wiki"):
        photo = photo_spec(m, rng, workdir)
        if photo:
            template, info, spec, shape = photo
            board = os.path.join(workdir, f"check_{m['id']}.png")
            selfie_art.board_png(spec, "panel_white", shape, board)
            q = sq.check(m["title"], m["kind"], board)
            print(f"Qualitaetscheck {m['title']} (Foto): {q}")
            if q["ok"] is None or q["ok"]:
                q["photo"] = info
                return template, "wikimedia", spec, shape, q
            raise QualityError(f"{m['title']} (Foto): {q['score']:.1f}/10 – {q['problem'] or q['seen']}")
        if m.get("trend"):  # ohne echtes Foto wird die Person nicht getroffen -> anderes Motiv
            raise QualityError(f"{m['title']}: kein frei lizenziertes Foto")
    best = None
    for n in range(TEMPLATE_TRIES):
        template = os.path.join(workdir, f"vorlage_{m['id']}.png")
        source = make_template(m, template, rng)
        spec, shape = build_spec(m, template, rng)
        board = os.path.join(workdir, f"check_{m['id']}.png")
        selfie_art.board_png(spec, "panel_white", shape, board)
        q = sq.check(m["title"], m["kind"], board)
        print(f"Qualitaetscheck {m['title']} (Versuch {n + 1}): {q}")
        if q["ok"] is None or q["ok"]:
            return template, source, spec, shape, q
        if best is None or q["score"] > best[4]["score"]:
            best = (template, source, spec, shape, q)
        if notify:
            notify(f"🤖 {m['title']}: Fadenbild nicht gut genug (Qualität {q['score']:.1f}, passt "
                   f"{q.get('match', 0):.1f}, „{q['seen']}“) – "
                   f"{'neue Vorlage' if n + 1 < TEMPLATE_TRIES else 'nehme ein anderes Motiv'}.")
    raise QualityError(f"{m['title']}: {best[4]['score']:.1f}/10 – {best[4]['problem'] or best[4]['seen']}")


def produce(m, rng, workdir, notify=None):
    os.makedirs(workdir, exist_ok=True)
    template, source, quality = None, None, None
    if m["kind"] != "illusion":
        template, source, spec, shape, quality = quality_checked_spec(m, rng, workdir, notify)
    else:
        spec, shape = build_spec(m, template, rng)
    panel = rng.choice(["panel_white", "panel_white", "panel_natural"])
    name = f"reel_{m['id']}_{datetime.now(timezone.utc):%Y%m%d_%H%M}"
    video = sa.render(spec, "dark_walnut", panel, shape, workdir, name)
    with open(os.path.join(workdir, f"{name}.json")) as f:
        info = json.load(f)
    post = {
        "type": "reel", "file": os.path.basename(video), "branch": MEDIA_BRANCH,
        "thumb_offset": int((info["seconds"] - 2.0) * 1000),  # Titelbild = fertiges Bild
        "caption": caption_for(m, spec, ((quality or {}).get("photo") or {}).get("credit", "")),
        "motif": m["id"], "kind": m["kind"], "title": m["title"],
        "template_source": source, "nails": len(spec["nails"]), "threads": len(spec["segs"]),
        "quality": quality,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    return video, post


# =========================================================================== Telegram


def telegram():
    import people_review as pr

    token = (os.environ.get("STRINGART_TELEGRAM_BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
             or "").strip()
    chat = (os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
    if not token or not chat:
        return None

    class TG(pr.Telegram):
        def send_video(self, path, caption, tok):
            kb = {"inline_keyboard": [[{"text": "✅ Jetzt posten", "callback_data": f"{pr.APPROVE}:{tok}"}],
                                      [{"text": "🔄 Anderes Motiv", "callback_data": f"{pr.REROLL}:{tok}"},
                                       {"text": "❌ Auslassen", "callback_data": f"{pr.REJECT}:{tok}"}]]}
            with open(path, "rb") as f:
                msg = self.call("sendVideo", files={"video": (os.path.basename(path), f, "video/mp4")},
                                http_timeout=300, chat_id=self.chat_id, caption=caption[:1024],
                                supports_streaming="true", reply_markup=json.dumps(kb))
            return msg["message_id"]

    return TG(token, chat)


def load_ready(ready_dir, out, cfg):
    """Vorgemerktes Vorschau-Reel (READY) -> (video, post, motiv) oder None. ready.json wird dabei
    entfernt, damit das Reel nur einmal verwendet wird."""
    if not os.path.exists(READY):
        return None
    with open(READY, encoding="utf-8") as f:
        want = json.load(f)
    os.remove(READY)
    if not ready_dir or not os.path.isdir(ready_dir):
        print("Vorgemerktes Reel nicht heruntergeladen - normales Motiv.")
        return None
    for root, _, files in os.walk(ready_dir):
        if "next_post.json" in files:
            with open(os.path.join(root, "next_post.json"), encoding="utf-8") as f:
                post = json.load(f)
            src = os.path.join(root, post["file"])
            if post.get("motif") == want.get("motif") and os.path.exists(src):
                os.makedirs(out, exist_ok=True)
                video = os.path.join(out, post["file"])
                if os.path.abspath(src) != os.path.abspath(video):
                    import shutil
                    shutil.copy(src, video)
                m = next((x for x in cfg["motifs"] if x["id"] == post["motif"]),
                         {"id": post["motif"], "kind": post.get("kind", "superhero"), "title": post["title"]})
                post["created_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                return video, post, m
    print(f"Vorgemerktes Reel {want.get('motif')} nicht gefunden - normales Motiv.")
    return None


def load_promo(cfg, slot, log, out, now=None):
    """Fertiges Werbe-Reel (motifs.json -> promos) statt des normalen Reels in diesem Termin.
    -> (video, post, motiv) oder None. Jedes Werbe-Reel nur einmal."""
    now = now or datetime.now(timezone.utc)
    posted = {e["id"] for e in log.get("posts", [])}
    for p in cfg.get("promos", []):
        if p.get("date") != now.date().isoformat() or p.get("slot") != slot or p["id"] in posted:
            continue
        src = os.path.join(ROOT, p["video"])
        if not os.path.exists(src):
            print(f"Werbe-Reel fehlt: {src}")
            continue
        import shutil
        os.makedirs(out, exist_ok=True)
        name = f"reel_{p['id']}.mp4"
        video = os.path.join(out, name)
        shutil.copy(src, video)
        post = {"type": "reel", "file": name, "thumb_offset": p.get("thumb_offset", 1000),
                "caption": p["caption"], "motif": p["id"], "kind": "promo", "title": p["title"],
                "created_at": now.isoformat(timespec="seconds")}
        return video, post, {"id": p["id"], "kind": "promo", "title": p["title"]}
    return None


def write_output(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            f.writelines(f"{k}={v}\n" for k, v in kv.items())
    print(kv)


def main():
    import people_review as pr

    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--target", help="Posting-Termin HH:MM (UTC)")
    g.add_argument("--wait-minutes", type=float)
    g.add_argument("--preview", action="store_true", help="nur rendern + per Telegram zeigen, nie posten")
    ap.add_argument("--motif")
    ap.add_argument("--kind")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--ready-dir", help="Ordner mit dem heruntergeladenen Vorschau-Reel (siehe READY)")
    ap.add_argument("--enqueue-ready", action="store_true",
                    help="nur das vorgemerkte Reel als next_post.json bereitlegen (fuer riddle_now)")
    args = ap.parse_args()
    if args.enqueue_ready:
        ready = load_ready(args.ready_dir, args.out, load_json(CONFIG, {}))
        if not ready:
            sys.exit("Kein vorgemerktes Reel gefunden.")
        _, post, m = ready
        with open(os.path.join(args.out, "next_post.json"), "w", encoding="utf-8") as f:
            json.dump(post, f, ensure_ascii=False, indent=2)
        log = load_json(LOG, {"posts": [], "skipped": []})
        now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        log["posts"].append({"id": m["id"], "kind": m["kind"], "date": now_iso, "title": m["title"]})
        with open(LOG, "w", encoding="utf-8") as f:
            json.dump(log, f, ensure_ascii=False, indent=1)
        print(f"Vorgemerktes Reel eingereiht: {m['title']}")
        return

    cfg = load_json(CONFIG, {})
    log = load_json(LOG, {"posts": [], "skipped": []})
    rng = random.Random()
    now = datetime.now(timezone.utc)
    if args.target:
        hh, mm = map(int, args.target.split(":"))
        deadline = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if deadline < now - timedelta(minutes=5):
            deadline += timedelta(days=1)
    else:
        deadline = now + timedelta(minutes=args.wait_minutes or 0)

    tg = telegram()
    if tg:
        tg.skip_old_updates()
    tried = []
    attempt, quality_fails = -1, 0
    while True:
        attempt += 1
        if attempt > MAX_REROLLS + min(quality_fails, MAX_QUALITY_FAILS):
            break
        if quality_fails and datetime.now(timezone.utc) > deadline - QUALITY_TIME_RESERVE:
            print("Keine Zeit mehr fuer weitere Motive.")
            break
        slot = {"11:07": "noon", "17:07": "evening", "22:07": "pattern"}.get(args.target or "")
        m = pick_motif(cfg, log, rng, kind=args.kind if attempt == 0 else None,
                       motif_id=args.motif if attempt == 0 else None, exclude=tried, slot=slot)
        tried.append(m["id"])
        print(f"Motiv: {m['title']} ({m['kind']})")
        notify = (lambda text: tg.call("sendMessage", chat_id=tg.chat_id, text=text)) if tg else None
        # Vorgemerkte Reels nur mittags/abends verbrauchen - der Muster-Termin bleibt ein Muster
        ready = (load_ready(args.ready_dir, args.out, cfg)
                 if attempt == 0 and not args.preview and slot != "pattern" else None)
        promo = load_promo(cfg, slot, log, args.out) if attempt == 0 and not args.preview else None
        if promo:  # Werbe-Reel ersetzt diesen Termin (mit 🔄 kommt doch das normale Reel)
            ready = promo
        if ready:
            video, post, m = ready
            tried[-1] = m["id"]
            print(f"Fertiges Reel aus der Vorschau: {m['title']}")
        try:
            if not ready:
                video, post = produce(m, rng, args.out, notify)
        except QualityError as e:
            print(f"Qualitaetscheck: {e} - anderes Motiv")
            quality_fails += 1
            log["skipped"].append({"id": m["id"], "date": now.isoformat(timespec="seconds"),
                                   "reason": "quality"})
            continue
        except Exception as e:  # noqa: BLE001
            print(f"Erstellung fehlgeschlagen: {e}")
            continue
        with open(os.path.join(args.out, "next_post.json"), "w", encoding="utf-8") as f:
            json.dump(post, f, ensure_ascii=False, indent=2)
        if args.preview:
            if tg:
                import string_quality as sq
                check = (sq.summary(post["quality"]) + "\n") if post.get("quality") else ""
                text = f"🧵 Vorschau (wird nicht gepostet): {m['title']}\n{check}\n{post['caption']}"
                tg.send_video(video, text, "x")
            write_output(publish="false", motif=m["id"])
            return
        decision = pr.APPROVE
        if tg:
            tok = secrets.token_hex(4)
            left = max(1, int((deadline - datetime.now(timezone.utc)).total_seconds() // 60))
            import string_quality as sq
            check = (sq.summary(post["quality"]) + "\n") if post.get("quality") else ""
            if slot != "evening" or os.environ.get("STRINGART_QUEUE") != "1":
                when = f"postet automatisch in ~{left} Min."
            elif m["kind"] in RIDDLE_KINDS:
                when = f"Rätsel-Story in ~{left} Min., Auflösung als Reel morgen Abend"
            else:
                when = "wird eingereiht, Post morgen Abend (ohne Rätsel)"
            msg = tg.send_video(video, f"🧵 Fadenbild: {m['title']} – {when}\n"
                                       f"{check}\n{post['caption']}", tok)
            decision = tg.wait_for_decision(tok, deadline) or pr.APPROVE
            tg.set_status(msg, {pr.APPROVE: "✅ Wird gepostet", pr.REROLL: "🔄 Anderes Motiv kommt",
                                pr.REJECT: "❌ Ausgelassen"}[decision])
        if decision == pr.APPROVE:
            log["posts"].append({"id": m["id"], "kind": m["kind"], "date": now.isoformat(timespec="seconds"),
                                 "title": m["title"]})
            with open(LOG, "w", encoding="utf-8") as f:
                json.dump(log, f, ensure_ascii=False, indent=1)
            write_output(publish="true", motif=m["id"], video=os.path.relpath(video, ROOT))
            return
        log["skipped"].append({"id": m["id"], "date": now.isoformat(timespec="seconds")})
        with open(LOG, "w", encoding="utf-8") as f:
            json.dump(log, f, ensure_ascii=False, indent=1)
        if decision == pr.REJECT or datetime.now(timezone.utc) >= deadline:
            break
    quality_fail = any(e.get("reason") == "quality" for e in log["skipped"]
                       if e.get("date") == now.isoformat(timespec="seconds"))
    if quality_fail and not args.preview and datetime.now(timezone.utc) < deadline:
        # Notfall (erst nach allen Versuchen): ein Muster statt Ausfall - immer klar erkennbar.
        # Abends landet es in der Warteschlange und kommt am naechsten Abend ohne Raetsel-Story.
        pats = [x for x in cfg["motifs"] if x["kind"] == "illusion" and not x.get("season")]
        m = pick_pattern(pats, log, rng)
        print(f"Ersatz-Motiv: {m['title']}")
        try:
            video, post = produce(m, rng, args.out)
        except Exception as e:  # noqa: BLE001
            print(f"Ersatz fehlgeschlagen: {e}")
        else:
            with open(os.path.join(args.out, "next_post.json"), "w", encoding="utf-8") as f:
                json.dump(post, f, ensure_ascii=False, indent=2)
            if tg:
                tg.call("sendMessage", chat_id=tg.chat_id,
                        text=f"🔁 Motive nicht gut erkennbar – stattdessen Muster: {m['title']}.")
            log["posts"].append({"id": m["id"], "kind": m["kind"], "date": now.isoformat(timespec="seconds"),
                                 "title": m["title"], "fallback": True})
            with open(LOG, "w", encoding="utf-8") as f:
                json.dump(log, f, ensure_ascii=False, indent=1)
            write_output(publish="true", motif=m["id"], video=os.path.relpath(video, ROOT))
            return
    if tg and quality_fail:
        tg.call("sendMessage", chat_id=tg.chat_id,
                text="⚠️ Kein Fadenbild-Post in diesem Termin: die Motive waren nicht gut erkennbar.")
    if quality_fail and not args.preview:  # abgelehnte Motive merken (nicht gleich wieder versuchen)
        with open(LOG, "w", encoding="utf-8") as f:
            json.dump(log, f, ensure_ascii=False, indent=1)
    write_output(publish="false")


if __name__ == "__main__":
    main()
