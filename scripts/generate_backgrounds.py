"""Wartungsskript (manuell per workflow_dispatch gestartet, NICHT im Daily-Workflow):
generiert N neue Hintergrundbilder fuer ein Thema ueber Cloudflare Workers AI
(FLUX.1-schnell) und legt sie in assets/backgrounds/<theme>/ ab, damit
generate_quote_reel.py sie fortan mitauswaehlt. Gedacht, um duenn besetzte
Themen (z.B. "garden") aufzufuellen - der Stock-Satz an Hintergruenden bleibt
die Basis, KI-Bilder ergaenzen ihn nur.

Benoetigte Umgebungsvariablen: CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN
(dieselben Secrets wie im tiktok_daily.yml Workflow)."""
import argparse
import base64
import os
import time

import requests
from common import BACKGROUNDS_DIR, THEMES

CLOUDFLARE_MODEL_ID = "@cf/black-forest-labs/flux-1-schnell"

STYLE_SUFFIX = (
    ", cinematic photo, moody dramatic lighting, dark atmospheric tones, "
    "vertical portrait composition, no text, no people, no watermark, high detail"
)

THEME_PROMPTS = {
    "galaxy": "a breathtaking view of a galaxy and the milky way at night from a mountain ridge",
    "beach": "a calm tropical beach with palm trees at golden hour, gentle waves",
    "city": "a futuristic smart city skyline at night with glowing skyscraper lights",
    "garden": "a tranquil japanese garden with a koi pond, stone lanterns and maple trees",
    "mountains": "a dramatic mountain range at dawn with mist in the valleys",
    "ocean": "a vast open ocean with rolling waves under a stormy dramatic sky",
    "nature": "a peaceful misty forest with sunbeams breaking through the trees",
}


def generate_image(prompt, account_id, api_token, max_wait_seconds=120):
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{CLOUDFLARE_MODEL_ID}"
    headers = {"Authorization": f"Bearer {api_token}"}
    payload = {"prompt": prompt, "steps": 8}
    waited = 0
    poll_interval = 10
    while True:
        resp = requests.post(url, headers=headers, json=payload, timeout=120)
        if resp.ok:
            data = resp.json()
            if data.get("success") and data.get("result", {}).get("image"):
                return base64.b64decode(data["result"]["image"])
            raise RuntimeError(f"Cloudflare-Antwort ohne Bild: {data}")
        if resp.status_code in (429, 503) and waited < max_wait_seconds:
            time.sleep(poll_interval)
            waited += poll_interval
            continue
        raise RuntimeError(f"Cloudflare-Anfrage fehlgeschlagen ({resp.status_code}): {resp.text}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--theme", required=True, choices=THEMES)
    parser.add_argument("--count", type=int, default=3)
    args = parser.parse_args()

    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    api_token = os.environ.get("CLOUDFLARE_API_TOKEN")
    if not account_id or not api_token:
        raise SystemExit("CLOUDFLARE_ACCOUNT_ID und CLOUDFLARE_API_TOKEN muessen gesetzt sein.")

    theme_dir = os.path.join(BACKGROUNDS_DIR, args.theme)
    os.makedirs(theme_dir, exist_ok=True)
    existing = len([f for f in os.listdir(theme_dir) if f.lower().endswith((".png", ".jpg", ".jpeg"))])

    prompt = THEME_PROMPTS[args.theme] + STYLE_SUFFIX
    for i in range(args.count):
        print(f"Generiere Hintergrund {i + 1}/{args.count} fuer Thema '{args.theme}'...")
        image_bytes = generate_image(prompt, account_id, api_token)
        filename = f"ai_{args.theme}_{existing + i + 1:03d}.jpg"
        output_path = os.path.join(theme_dir, filename)
        with open(output_path, "wb") as f:
            f.write(image_bytes)
        print(f"Gespeichert: {output_path}")


if __name__ == "__main__":
    main()
