"""Zutatenbilder fuer die Grillbibel-Reels (Pollinations, Ersatz Cloudflare Workers AI).

Liest content/grillbibel/zutaten.json (Name -> englische Beschreibung) und legt fehlende
Bilder unter assets/grillbibel/zutaten_roh/<name>.jpg ab. Sie werden danach freigestellt
und als assets/grillbibel/zutaten/<name>.webp gespeichert - nur diese nutzt das Reel.

  python grillbibel_zutaten.py              (fehlende erzeugen)
  python grillbibel_zutaten.py --redo mais  (bestimmte neu erzeugen, kommagetrennt)
"""
import argparse
import base64
import json
import os
import random
import sys
import time

import requests

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
LISTE = os.path.join(ROOT, "content", "grillbibel", "zutaten.json")
ROH = os.path.join(ROOT, "assets", "grillbibel", "zutaten_roh")
FERTIG = os.path.join(ROOT, "assets", "grillbibel", "zutaten")
MODEL = "@cf/black-forest-labs/flux-1-schnell"
STIL = ("Professional product photo of {}, centered, fully visible with margin on all sides, isolated on a "
        "pure plain white background, no shadow, soft studio light, sharp focus, photorealistic, "
        "no text, no hands")


def pollinations(prompt, breite, hoehe, modell="tongyi-mai/z-image-turbo", http=requests):
    token = os.environ.get("POLLI_TOKEN", "").strip()
    if not token:
        raise RuntimeError("POLLI_TOKEN fehlt")
    resp = http.get(f"https://gen.pollinations.ai/image/{requests.utils.quote(prompt, safe='')}",
                    params={"model": modell, "width": breite, "height": hoehe, "nologo": "true",
                            "seed": random.randint(1, 2**31 - 1)},
                    headers={"Authorization": f"Bearer {token}"}, timeout=240)
    if resp.ok and resp.headers.get("Content-Type", "").startswith("image/"):
        return resp.content
    raise RuntimeError(f"Pollinations HTTP {resp.status_code}: {resp.text[:200]}")


def erzeuge(beschreibung, account, token):
    try:
        return pollinations(STIL.format(beschreibung), 1024, 1024)
    except (RuntimeError, requests.RequestException) as exc:
        print(f"{str(exc)[:200]} - Cloudflare als Ersatz")
    return cloudflare(beschreibung, account, token)


def cloudflare(beschreibung, account, token, http=requests):
    resp = http.post(f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{MODEL}",
                     headers={"Authorization": f"Bearer {token}"},
                     json={"prompt": STIL.format(beschreibung), "steps": 6}, timeout=120)
    if not resp.ok:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
    return base64.b64decode(resp.json()["result"]["image"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--redo", default="")
    parser.add_argument("--max", type=int, default=60, help="hoechstens so viele Bilder je Lauf")
    args = parser.parse_args()
    account = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    if not account or not token:
        sys.exit("CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN fehlen")
    with open(LISTE, encoding="utf-8") as f:
        liste = json.load(f)
    neu = {n for n in args.redo.split(",") if n}
    os.makedirs(ROH, exist_ok=True)
    fehler = fertig = 0
    for name, text in liste.items():
        roh = os.path.join(ROH, f"{name}.jpg")
        da = os.path.exists(roh) or os.path.exists(os.path.join(FERTIG, f"{name}.webp"))
        if (neu and name not in neu) or (not neu and da):
            continue
        if fertig >= args.max:
            print("Obergrenze erreicht, der Rest folgt beim naechsten Lauf.")
            break
        for versuch in (1, 2):
            try:
                with open(roh, "wb") as f:
                    f.write(erzeuge(text, account, token))
                print("ok", name)
                fertig += 1
                break
            except (RuntimeError, KeyError, requests.RequestException) as exc:
                print(f"{name} (Versuch {versuch}): {exc}")
                if os.path.exists(roh) and os.path.getsize(roh) == 0:
                    os.remove(roh)
                time.sleep(3)
        else:
            fehler += 1
            if fehler >= 2:
                print("Abbruch nach mehreren Fehlern (Tageskontingent?).")
                break


if __name__ == "__main__":
    main()
