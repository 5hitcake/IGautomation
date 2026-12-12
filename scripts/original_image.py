"""Echtes Foto zur Geschichte: das Titelbild des Wikipedia-Artikels, nur wenn es frei lizenziert
auf Wikimedia Commons liegt (gemeinfrei, CC0, CC BY, CC BY-SA). Fair-Use-Bilder der englischen
Wikipedia werden nie verwendet.

Das Foto wird zum ersten Bild (Hook) des Reels und dient als Vorlage fuer die KI-Bilder der Szenen,
in denen derselbe Gegenstand/Ort vorkommt - so sieht z.B. der Lykurgos-Becher in jedem Bild gleich aus.
Die Quellenangabe (Urheber, Lizenz) kommt in die Caption.
"""

import re
import time
import urllib.parse

import requests

USER_AGENT = "IGautomation-StoryBot/1.0 (https://github.com/5hitcake/igautomation)"
HTTP = requests.Session()
HTTP.headers["User-Agent"] = USER_AGENT
FREE_LICENSE = re.compile(r"public domain|gemeinfrei|\bpd\b|cc0|cc[ -]by", re.I)
NON_FREE = re.compile(r"fair use|non-free|nicht frei|copyrighted", re.I)
THUMB_WIDTH = 2400  # gross genug, damit auch ein Ausschnitt aus Querformat scharf bleibt
# Fuer Grusel: keine Fotos von Menschen (Opfer, Taeter, Portraets) und keine Leichen/Tatortfotos.
PEOPLE = re.compile(
    r"portrait|people|\bmen\b|women|victim|corpse|dead bod|body of|mug ?shot|murderer|criminal|"
    r"person|selfie|opfer|leiche|t[äa]ter|bildnis|crime scene|autopsy|funeral|grave of|tomb of",
    re.I,
)

# Woerter, die in Bildbeschreibungen keine Aussage ueber den Hauptgegenstand machen.
GENERIC = {
    "with",
    "the",
    "and",
    "for",
    "its",
    "his",
    "her",
    "are",
    "was",
    "one",
    "two",
    "from",
    "into",
    "over",
    "under",
    "near",
    "view",
    "close",
    "detailed",
    "detail",
    "dark",
    "light",
    "lit",
    "night",
    "background",
    "foreground",
    "scene",
    "image",
    "photo",
    "people",
    "person",
    "figure",
    "silhouette",
    "shadow",
    "shadows",
    "room",
    "dramatic",
    "eerie",
    "old",
    "ancient",
    "glowing",
    "inside",
    "outside",
    "front",
    "side",
    "top",
    "showing",
    "shining",
    "color",
    "colour",
    "similar",
    "display",
    "museum",
    "case",
    "highlighted",
    "cinematic",
    "atmosphere",
    "misty",
    "foggy",
    "man",
    "men",
    "woman",
    "red",
    "blue",
    "new",
    "like",
    "design",
    "working",
    "table",
    "wall",
}


def _strip_html(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(text or ""))).strip()


def page_from_source(source):
    """'https://de.wikipedia.org/wiki/Lykurgos-Becher' -> ('de', 'Lykurgos-Becher')."""
    m = re.match(r"https?://(\w+)\.wikipedia\.org/wiki/(.+)", source or "")
    if not m:
        return None, None
    return m.group(1), urllib.parse.unquote(m.group(2)).replace("_", " ")


def _get(url, params, retries=4):
    for attempt in range(retries):
        resp = HTTP.get(url, params={"format": "json", "formatversion": 2, **params}, timeout=30)
        if resp.status_code == 429 or resp.status_code >= 500:
            time.sleep(5 * (attempt + 1))
            continue
        resp.raise_for_status()
        return resp.json()
    raise RuntimeError(f"Wikipedia/Commons nicht erreichbar ({resp.status_code})")


def download(url):
    resp = HTTP.get(url, timeout=60)
    resp.raise_for_status()
    return resp.content


def fetch_original(lang, title, avoid_people=False):
    """Gibt {url, file, author, license, description, page} zurueck oder None.
    avoid_people: Foto verwerfen, wenn Kategorien/Beschreibung auf Menschen, Opfer oder Leichen deuten."""
    if not lang or not title:
        return None
    data = _get(
        f"https://{lang}.wikipedia.org/w/api.php",
        {"action": "query", "prop": "pageimages", "piprop": "name", "titles": title, "redirects": 1},
    )
    pages = data.get("query", {}).get("pages", [])
    name = pages[0].get("pageimage") if pages else None
    if not name:
        return None
    info = _get(
        "https://commons.wikimedia.org/w/api.php",
        {
            "action": "query",
            "titles": f"File:{name}",
            "prop": "imageinfo|categories",
            "cllimit": 50,
            "iiprop": "url|extmetadata|mime",
            "iiurlwidth": THUMB_WIDTH,
        },
    )
    pages = info.get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing") or not pages[0].get("imageinfo"):
        return None  # nicht auf Commons (z.B. lokales Fair-Use-Bild) -> nicht verwenden
    ii = pages[0]["imageinfo"][0]
    if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
        return None
    meta = ii.get("extmetadata", {})
    lic = _strip_html(meta.get("LicenseShortName", {}).get("value"))
    usage = _strip_html(meta.get("UsageTerms", {}).get("value"))
    if not FREE_LICENSE.search(f"{lic} {usage}") or NON_FREE.search(f"{lic} {usage}"):
        return None
    description = _strip_html(meta.get("ImageDescription", {}).get("value"))
    if avoid_people:
        cats = " ".join(c.get("title", "") for c in pages[0].get("categories", []))
        cats += " " + _strip_html(meta.get("Categories", {}).get("value"))
        if PEOPLE.search(f"{cats} {description} {name}"):
            return None
    author = _strip_html(meta.get("Artist", {}).get("value")) or "unbekannt"
    return {
        "url": ii.get("thumburl") or ii["url"],
        "file": name,
        "author": author[:80],
        "license": lic or usage,
        "description": description[:300],
        "page": ii.get(
            "descriptionurl", f"https://commons.wikimedia.org/wiki/File:{urllib.parse.quote(name)}"
        ),
    }


def credit_line(original):
    return f"📷 Titelbild: {original['author']} / Wikimedia Commons ({original['license']})"


def _keywords(text):
    """Inhaltswoerter, vereinheitlicht (k->c, y->i) und auf 6 Zeichen gekuerzt, damit z.B.
    'Lykurgos-Becher' und 'Lycurgus Cup' denselben Namen treffen."""
    words = {w for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in GENERIC}
    return {w.replace("k", "c").replace("y", "i")[:6] for w in words}


def scenes_with_original(story, original):
    """Indizes der Szenen, die denselben Gegenstand zeigen wie das Original.
    Vorrang hat die Markierung "ref" aus dem Writer; sonst Wortvergleich mit Hook-Bild und
    Fotobeschreibung."""
    scenes = story.get("scenes", [])
    if any("ref" in sc for sc in scenes):
        return [i for i, sc in enumerate(scenes) if sc.get("ref")]
    anchor = _keywords(story["hook"].get("image")) | _keywords(original.get("description"))
    anchor |= _keywords(re.sub(r"\.\w+$", "", original.get("file", "")).replace("_", " "))
    return [i for i, sc in enumerate(scenes) if _keywords(sc.get("image")) & anchor]
