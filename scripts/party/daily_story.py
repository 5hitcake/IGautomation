# ruff: noqa: E501
"""ARCADE RIVALS – Mitternachts-Story mit der Top 10 des abgelaufenen Spieltags.

Holt /api/daily von der Online-Plattform (nur Spieler mit Zustimmung "darf auf Instagram erscheinen")
und zeichnet eine Story (1080x1920, Pixel-Look). Gepostet wird nur, wenn der Spiel-des-Tages-Modus
eingeschaltet ist (DAILY_MODE in platform/wrangler.toml) und genug echte Spieler da waren.

python scripts/party/daily_story.py [--day 2026-12-28] [--force] [--min-players 20]
Ausgabe: assets/arcade_daily/story_<tag>.png + next_story.json; GITHUB_OUTPUT: ready=true|false
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from font import draw_text  # noqa: E402
from partykit import BG, GOLD, INK, WHITE, stars, text_width  # noqa: E402

BASE = "https://arcade-rivals.5hitcake92.workers.dev"
OUT_DIR = os.path.join(ROOT, "assets", "arcade_daily")
MEDIA_BRANCH = "arcade-daily-media"
BERLIN = ZoneInfo("Europe/Berlin")
W, H, SCALE = 180, 320, 6
GREY = (120, 116, 140)
DAILY_PLAN = ["lavaclimb", "blockstack", "snakes", "coinmaze", "quadpong", "bombgrid", "sumoice"]
TITLES = {"sumoice": "SUMO ICE", "blockstack": "BLOCK STACK", "snakes": "LIGHT SNAKES", "coinmaze": "COIN MAZE",
          "quadpong": "QUAD PONG", "bombgrid": "BOMB GRID", "lavaclimb": "LAVA CLIMB"}


def player_colors():
    """Profilfarben wie im Browser (platform/public/js/looks.js)."""
    src = open(os.path.join(ROOT, "platform", "public", "js", "looks.js"), encoding="utf-8").read()
    m = re.search(r"COLORS = \[([^\]]*)\]", src)
    return [tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) for h in re.findall(r'"(#[0-9a-fA-F]{6})"', m.group(1))]


def puck(d, cx, cy, col, r=5):
    d.ellipse([cx - r - 1, cy - r - 1, cx + r + 1, cy + r + 1], fill=INK)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=tuple(int(v * 0.7) for v in col))
    d.ellipse([cx - r + 1, cy - r, cx + r - 1, cy + r - 2], fill=col)
    d.rectangle([cx - 3, cy - 1, cx - 2, cy + 1], fill=WHITE)
    d.rectangle([cx + 1, cy - 1, cx + 2, cy + 1], fill=WHITE)
    d.point((cx - 2, cy), fill=INK)
    d.point((cx + 2, cy), fill=INK)


def render(data, today_game, path):
    colors = player_colors()
    img = Image.new("RGBA", (W, H), BG + (255,))
    stars(img, 3.0, n=70)
    d = ImageDraw.Draw(img)
    draw_text(img, (W // 2, 18), "ARCADE RIVALS", GOLD, 2, shadow=INK, center=True)
    day = datetime.strptime(data["day"], "%Y-%m-%d")
    draw_text(img, (W // 2, 38), f"TOP 10 - {day.strftime('%a %d.%m.').upper()}", WHITE, 1, shadow=INK, center=True)
    title = data["title"]
    s = 2 if text_width(title, 2) <= W - 10 else 1
    d.rectangle([0, 48, W, 66], fill=INK)
    draw_text(img, (W // 2, 52 if s == 2 else 55), title, GOLD, s, center=True)
    y = 72
    for k, p in enumerate(data["top"][:10]):
        rank = k + 1
        col = colors[p["color"] % len(colors)]
        bg = (60, 48, 20) if rank == 1 else (46, 38, 82) if rank <= 3 else (33, 26, 60)
        d.rectangle([8, y, W - 9, y + 15], fill=bg)
        if rank <= 3:
            d.rectangle([8, y, W - 9, y + 15], outline=[GOLD, (200, 200, 220), (205, 127, 50)][rank - 1])
        draw_text(img, (20, y + 5), str(rank), GOLD if rank <= 3 else GREY, 1, center=True)
        puck(d, 36, y + 8, col)
        draw_text(img, (46, y + 5), re.sub(r"[^A-Z0-9-]", "-", p["name"].upper())[:12], WHITE, 1)
        pts = f"{p['points']}P"
        draw_text(img, (W - 13 - text_width(pts), y + 5), pts, GOLD if rank == 1 else WHITE, 1)
        y += 18
    draw_text(img, (W // 2, y + 2), f"{data['players']} PLAYERS YESTERDAY", GREY, 1, center=True)
    d.rectangle([0, 262, W, 292], fill=INK)
    draw_text(img, (W // 2, 266), f"TODAY: {TITLES[today_game]}", WHITE, 1, center=True)
    draw_text(img, (W // 2, 279), "PLAY FREE - LINK IN BIO", GOLD, 1, center=True)
    img = img.convert("RGB").resize((W * SCALE, H * SCALE), Image.NEAREST)
    img.save(path)


def write_output(**values):
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            for k, v in values.items():
                fh.write(f"{k}={v}\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", help="Spieltag (Standard: gestern, deutsche Zeit)")
    ap.add_argument("--force", action="store_true", help="auch ohne Spiel-des-Tages-Modus / zu wenige Spieler")
    ap.add_argument("--min-players", type=int, default=20)
    ap.add_argument("--base", default=BASE)
    args = ap.parse_args()
    now = datetime.now(BERLIN)
    day = args.day or (now - timedelta(days=1)).strftime("%Y-%m-%d")
    r = requests.get(f"{args.base}/api/daily", params={"day": day}, timeout=30, headers={"User-Agent": "arcade-rivals-story"})
    r.raise_for_status()
    data = r.json()
    print(f"{day}: {data['title']}, {data['players']} Spieler, {len(data['top'])} oeffentlich, Modus {'an' if data['daily'] else 'aus'}")
    why = None
    if not data["daily"]:
        why = "Spiel-des-Tages-Modus ist aus (DAILY_MODE)"
    elif data["players"] < args.min_players:
        why = f"nur {data['players']} echte Spieler (mindestens {args.min_players})"
    elif len(data["top"]) < 3:
        why = "weniger als 3 Spieler mit Zustimmung"
    if why and not args.force:
        print(f"Keine Story: {why}")
        write_output(ready="false")
        return
    if not data["top"]:
        print("Keine Story: niemand in der Liste")
        write_output(ready="false")
        return
    os.makedirs(OUT_DIR, exist_ok=True)
    fname = f"story_{day}.png"
    today_game = DAILY_PLAN[(datetime.strptime(day, "%Y-%m-%d").weekday() + 2) % 7]   # Folgetag
    render(data, today_game, os.path.join(OUT_DIR, fname))
    with open(os.path.join(OUT_DIR, "next_story.json"), "w", encoding="utf-8") as fh:
        json.dump({"type": "story", "file": fname, "branch": MEDIA_BRANCH}, fh, indent=2)
    print(f"Story: {os.path.join(OUT_DIR, fname)}")
    write_output(ready="true", file=fname)


if __name__ == "__main__":
    main()
