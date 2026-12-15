"""Qualitaetscheck fuer Fadenbild-Posts: erkennt man das Motiv ueberhaupt?

Reine Messwerte (Dunkelanteil, Kontrast) helfen hier nicht - der unerkennbare Adler vom 30.11.
lag mit seinen Werten mitten zwischen gelungenen Portraets. Entscheidend ist, ob ein Betrachter
das Motiv in zwei Sekunden erkennt. Deshalb "schaut" eine Bild-KI auf das fertig berechnete
Fadenbild (vor dem teuren Video-Rendern) und bewertet es.

Ablauf: zuerst blind beschreiben lassen (ohne den Titel zu verraten), dann bewerten, ob es klar
als das gewuenschte Motiv erkennbar ist. Zwei Werte: quality (klares Portraet, Augen) und match
(passt zum Titel) - siehe MIN_QUALITY / MIN_MATCH.
Ist keine Bild-KI erreichbar, blockiert der Check nicht (ok=None) - dann entscheidet wie bisher
die Telegram-Vorschau.
"""

import base64
import io
import json
import os
import re

import requests
from PIL import Image

# Bewertung in ZWEI Teilen (12.12.): Vorher fragte der Check "erkennt man in 2 Sekunden OHNE Text,
# dass es <Titel> ist?". Das ist fuer schwarzen Faden kaum zu schaffen: 47 Checks, Mittel 4,5/10,
# nur Darth Vader/Joker/Tiger ueber 7. Haeufigste Gruende: "generic face", "signature colours
# missing" - also gar kein Qualitaetsproblem. Jetzt getrennt:
#   quality: ist es ein klares, gelungenes Fadenportraet (Gesicht lesbar, AUGEN deutlich)?
#   match:   passt es zu <Titel> (sieht aus wie, widerspricht nicht)?
# Test 12.12. (Harley, Scream, Black Panther, Panda, Wednesday, Gandalf): "quality" liegt fast immer
# bei 6,0-6,4 - darueber trennt die KI kaum. Die Aussortierung leistet jetzt vor allem "match"
# (Harley 2,8-4,2, Black Panther 4,8 raus; Wednesday 6,0, Panda 6,3 durch).
MIN_QUALITY = 6.0  # klares Portraet, Augen sichtbar (mit Nachkommastelle)
MIN_MATCH = 5.0    # "koennte <Titel> sein" reicht - Farben/Kostuemdetails kann Faden nicht zeigen
MIN_SCORE = MIN_QUALITY  # fuer Anzeigen/Altcode

PROMPT = """This photo shows a piece of STRING ART: black thread stretched between nails on a board.
Only the thread forms the picture, so judge it like a black-and-white pencil sketch, not a photo.
Colours can never be shown - never mark it down for missing colours.

1. "seen": describe in a few words what you see, without being told what it should be.
2. "quality" (0.0-10.0, one decimal): is this a clear, good-looking string-art portrait?
   10 = crisp, clearly structured face or head; 5 = readable with effort; 0 = abstract lines/blob.
   The EYES matter most: for a face (person, character, animal) the eyes must be clearly visible as
   distinct dark shapes. Eyes missing, blurred or lost in a dark mass -> quality below 6.
3. "match" (0.0-10.0, one decimal): it is meant to show "{title}" ({hint}). Knowing that, does it
   plausibly look like it (hair, silhouette, mask, typical features)? 10 = clearly them,
   5 = could be them, 0 = clearly something else.

Answer ONLY with JSON:
{{"seen": "...", "quality": 0.0, "match": 0.0, "problem": "short reason if quality < 7 or match < 5"}}"""


def preview_jpeg(board_png_path, size=768):
    """Fadenbild (transparentes PNG der Platte) auf Weiss, verkleinert, als JPEG-Bytes."""
    img = Image.open(board_png_path).convert("RGBA")
    bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
    bg.alpha_composite(img)
    out = io.BytesIO()
    bg.convert("RGB").resize((size, size), Image.LANCZOS).save(out, "JPEG", quality=88)
    return out.getvalue()


def parse_answer(text):
    """JSON aus der KI-Antwort holen (auch wenn sie Text drumherum schreibt)."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError(f"keine JSON-Antwort: {text[:120]!r}")
    data = json.loads(m.group(0))
    clip = lambda v: max(0.0, min(10.0, float(v)))  # noqa: E731
    quality = clip(data.get("quality", data.get("score", 0)))
    match = clip(data.get("match", quality))  # alte Antwortform ohne "match": wie quality
    return {"seen": str(data.get("seen", ""))[:160], "score": quality, "match": match,
            "problem": str(data.get("problem", ""))[:160]}


def _messages(prompt, jpeg):
    url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
    return [{"role": "user", "content": [{"type": "text", "text": prompt},
                                         {"type": "image_url", "image_url": {"url": url}}]}]


def _ask_pollinations(prompt, jpeg):
    token = os.environ.get("POLLI_TOKEN", "").strip()
    r = requests.post("https://gen.pollinations.ai/v1/chat/completions", timeout=120,
                      headers={"Authorization": f"Bearer {token}"} if token else {},
                      json={"model": "openai", "messages": _messages(prompt, jpeg), "temperature": 0.2})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _ask_cloudflare(prompt, jpeg):
    acc, tok = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN")
    if not acc or not tok:
        raise RuntimeError("Cloudflare-Zugang fehlt")
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/meta/llama-4-scout-17b-16e-instruct"
    r = requests.post(url, headers={"Authorization": f"Bearer {tok}"}, timeout=120,
                      json={"messages": _messages(prompt, jpeg), "max_tokens": 300, "temperature": 0.2})
    r.raise_for_status()
    out = r.json().get("result", {}).get("response")
    return json.dumps(out) if isinstance(out, (dict, list)) else (out or "")


HINTS = {"animal": "an animal", "superhero": "a well-known movie/comic character", "game": "a person",
         "icon": "a famous person or painting", "building": "a famous building",
         "trending": "a famous person or character", "object": "an object"}


def check(title, kind, board_png_path, askers=None):
    """-> dict(ok=True/False/None, score, seen, problem, by)."""
    prompt = PROMPT.format(title=title, hint=HINTS.get(kind, "a portrait"))
    jpeg = preview_jpeg(board_png_path)
    errors = []
    for name, ask in (askers or (("pollinations", _ask_pollinations), ("cloudflare", _ask_cloudflare))):
        try:
            res = parse_answer(ask(prompt, jpeg))
            res.update(ok=res["score"] >= MIN_QUALITY and res["match"] >= MIN_MATCH, by=name)
            return res
        except Exception as e:  # noqa: BLE001 - naechste KI probieren
            errors.append(f"{name}: {e}")
    return {"ok": None, "score": None, "match": None, "seen": "", "problem": "; ".join(errors)[:200],
            "by": None}


def summary(res):
    if res["ok"] is None:
        return "🤖 Qualitätscheck nicht verfügbar"
    mark = "✅" if res["ok"] else "⚠️"
    return (f"🤖 Qualitätscheck {mark} Qualität {res['score']:.1f}/10 · passt {res.get('match', 0):.1f}/10"
            f" – erkannt: „{res['seen']}“")
