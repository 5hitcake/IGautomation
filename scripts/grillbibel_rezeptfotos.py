"""Rezeptfotos fuer die Grillbibel-Website ueber Pollinations erzeugen (Beschreibungen: rezeptfotos.json).

Schreibt je Rezept zwei Vorschlaege nach out_rezeptfotos/<name>_<n>.jpg. Ausgewaehlt wird von Hand.
"""
import argparse
import json
import os
import sys

import requests
from grillbibel_zutaten import ROOT, pollinations

STIL = ("Photorealistic food photograph. {}. Natural warm light, shallow depth of field, appetizing, realistic "
        "texture and proportions, no people, no hands, no text, no logo")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--nur", default="", help="Namen, kommagetrennt")
    parser.add_argument("--modell", default="tongyi-mai/z-image-turbo")
    parser.add_argument("--anzahl", type=int, default=2)
    args = parser.parse_args()
    with open(os.path.join(ROOT, "content", "grillbibel", "rezeptfotos.json"), encoding="utf-8") as f:
        liste = json.load(f)
    nur = {n for n in args.nur.split(",") if n}
    ziel = os.path.join(ROOT, "out_rezeptfotos")
    os.makedirs(ziel, exist_ok=True)
    fehler = 0
    for name, text in liste.items():
        if nur and name not in nur:
            continue
        for n in range(1, args.anzahl + 1):
            try:
                bild = pollinations(STIL.format(text), 1344, 1024, args.modell)
            except (RuntimeError, requests.RequestException) as exc:
                print(f"{name}: {str(exc)[:200]}")
                fehler += 1
                if fehler >= 4:
                    sys.exit("Abbruch nach mehreren Fehlern (Guthaben?).")
                continue
            with open(os.path.join(ziel, f"{name}_{n}.jpg"), "wb") as f:
                f.write(bild)
            print("ok", name, n)


if __name__ == "__main__":
    main()
