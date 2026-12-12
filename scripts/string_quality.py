"""Qualitaetscheck fuer Fadenbild-Posts: erkennt man das Motiv ueberhaupt?

Reine Messwerte (Dunkelanteil, Kontrast) helfen hier nicht - der unerkennbare Adler vom 30.11.
lag mit seinen Werten mitten zwischen gelungenen Portraets. Entscheidend ist, ob ein Betrachter
das Motiv in zwei Sekunden erkennt. Deshalb "schaut" eine Bild-KI auf das fertig berechnete
Fadenbild (vor dem teuren Video-Rendern) und bewertet es.

Ablauf: zuerst blind beschreiben lassen (ohne den Titel zu verraten), dann bewerten, ob es klar
als das gewuenschte Motiv erkennbar ist (0-10). Ab MIN_SCORE (6,5) gilt das Bild als gut.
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

# 7 liess kaum noch etwas durch, 6 liess knappe Faelle durch (Sonic, Wolverine) -> dazwischen.
# Die KI bewertet dafuer mit einer Nachkommastelle.
MIN_SCORE = 6.5

PROMPT = """This photo shows a piece of STRING ART: black thread stretched between nails on a board.
Only the thread forms the picture, so judge it like a pencil sketch, not like a photo.

1. First, describe in a few words what you see, without being told what it should be.
2. Then rate: would an average Instagram viewer recognise it as "{title}" ({hint}) within two
   seconds, without reading the caption? 0 = unrecognisable shapes, 5 = only with effort,
   10 = instantly obvious. Use one decimal (e.g. 6.4) to separate close cases.
   The EYES matter most: for a face (person, character, animal) the eyes must be clearly visible
   as distinct dark shapes. If the eyes are missing, blurred or lost in a dark mass, the score must
   be below 6.

Answer ONLY with JSON:
{{"seen": "...", "score": 0.0-10.0, "problem": "short reason if score < 7, else empty"}}"""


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
    score = float(data.get("score", 0))
    return {"seen": str(data.get("seen", ""))[:160], "score": max(0.0, min(10.0, score)),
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
         "trending": "a famous person or character"}


def check(title, kind, board_png_path, askers=None):
    """-> dict(ok=True/False/None, score, seen, problem, by)."""
    prompt = PROMPT.format(title=title, hint=HINTS.get(kind, "a portrait"))
    jpeg = preview_jpeg(board_png_path)
    errors = []
    for name, ask in (askers or (("pollinations", _ask_pollinations), ("cloudflare", _ask_cloudflare))):
        try:
            res = parse_answer(ask(prompt, jpeg))
            res.update(ok=res["score"] >= MIN_SCORE, by=name)
            return res
        except Exception as e:  # noqa: BLE001 - naechste KI probieren
            errors.append(f"{name}: {e}")
    return {"ok": None, "score": None, "seen": "", "problem": "; ".join(errors)[:200], "by": None}


def summary(res):
    if res["ok"] is None:
        return "🤖 Qualitätscheck nicht verfügbar"
    mark = "✅" if res["ok"] else "⚠️"
    return f"🤖 Qualitätscheck {mark} {res['score']:.1f}/10 – erkannt: „{res['seen']}“"
