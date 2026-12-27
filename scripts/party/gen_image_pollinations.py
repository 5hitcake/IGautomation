"""Bilder fuer ARCADE RIVALS ueber pollinations.ai erzeugen (z. B. Bedienelemente als Foto).

Liest den Schluessel aus POLLINATIONS_API_KEY und schreibt PNG/JPG nach --out.
Mehrere Startwerte (--seeds) ergeben mehrere Varianten zum Aussuchen.
"""
import argparse
import os
import sys
import time
import urllib.parse

import requests

API = "https://gen.pollinations.ai/image/"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--name", default="image")
    ap.add_argument("--models", default="flux")
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--size", default="1024x1024")
    ap.add_argument("--out", default="out_images")
    a = ap.parse_args()
    key = os.environ.get("POLLINATIONS_API_KEY", "")
    if not key:
        sys.exit("POLLINATIONS_API_KEY fehlt")
    w, h = a.size.split("x")
    os.makedirs(a.out, exist_ok=True)
    ok = 0
    for model in a.models.split(","):
        for seed in range(1, a.seeds + 1):
            url = API + urllib.parse.quote(a.prompt)
            params = {"model": model.strip(), "width": w, "height": h, "seed": seed,
                      "nologo": "true", "enhance": "false"}
            for _attempt in range(3):
                try:
                    r = requests.get(url, params=params, timeout=300,
                                     headers={"Authorization": f"Bearer {key}"})
                except requests.RequestException as e:
                    print("Fehler", model, seed, e)
                    time.sleep(5)
                    continue
                ct = r.headers.get("content-type", "")
                if r.ok and ct.startswith("image/"):
                    ext = "png" if "png" in ct else "jpg"
                    path = os.path.join(a.out, f"{a.name}_{model.strip()}_{seed}.{ext}")
                    open(path, "wb").write(r.content)
                    print("ok", path, len(r.content))
                    ok += 1
                    break
                print("Fehler", model, seed, r.status_code, r.text[:200])
                time.sleep(5)
    if not ok:
        sys.exit("kein Bild erzeugt")


if __name__ == "__main__":
    main()
