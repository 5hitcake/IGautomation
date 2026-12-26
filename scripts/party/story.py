# ruff: noqa: E501
"""Story zum Reel: Intro + Spieltitel aus dem Reel (8,2 s), danach eine Abschlusskarte
"WHO WINS? / FULL GAME ON OUR PROFILE / COMMENT 1-4" (4 s). Bleibt unter 15 s, damit Instagram
die Story nicht aufteilt.

Interaktive Sticker (Umfrage, Quiz, Link) kann die Instagram-Schnittstelle nicht setzen, deshalb
zeigt die Karte die Abstimmung per Kommentar.

python scripts/party/story.py reel.mp4 story.mp4
"""
import math
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio import Track, freq, tone  # noqa: E402
from figures import CHARACTERS  # noqa: E402
from font import draw_text  # noqa: E402
from partykit import BG, GOLD, WHITE, face, stars  # noqa: E402
from render import FPS, H, W, write_video  # noqa: E402

CUT_S = 8.2   # Intro (6,0 s) + Titelkarte (2,2 s)
CARD_S = 4.0
EXPR = ["laugh", "point", "fistpump", "idle"]


def card_frame(t):
    img = Image.new("RGBA", (W, H), BG + (255,))
    stars(img, t + 20, n=60)
    d = ImageDraw.Draw(img)
    pop = min(1.0, t / 0.35)
    draw_text(img, (W // 2, 34), "WHO", GOLD, 4, shadow=(10, 6, 20), center=True)
    draw_text(img, (W // 2, 66), "WINS?", GOLD, 4, shadow=(10, 6, 20), center=True)
    for i, c in enumerate(CHARACTERS):
        col, row = i % 2, i // 2
        cx, cy = 50 + col * 80, 122 + row * 74
        bob = int(math.sin(t * 6 + i * 1.6) * 2)
        size = int(48 * (0.6 + 0.4 * pop))
        f = face(c["key"], EXPR[i]).resize((size, size), Image.NEAREST)
        d.rectangle([cx - 27, cy - 27 + bob, cx + 27, cy + 27 + bob], fill=tuple(int(v * 0.45) for v in c["color"]),
                    outline=c["color"], width=2)
        img.alpha_composite(f, (cx - size // 2, cy - size // 2 + bob))
        d.rectangle([cx - 27, cy + 21 + bob, cx - 17, cy + 31 + bob], fill=c["color"])
        draw_text(img, (cx - 22, cy + 23 + bob), str(i + 1), WHITE, 1, center=True)
        draw_text(img, (cx + 4, cy + 33 + bob), c["name"], c["light"], 1, center=True)
    blink = int(t * 3) % 2 == 0
    draw_text(img, (W // 2, 246), "COMMENT 1 2 3 4", WHITE, 1, center=True)
    draw_text(img, (W // 2, 259), "FULL GAME ON", GOLD if blink else WHITE, 2, center=True)
    draw_text(img, (W // 2, 277), "OUR PROFILE", GOLD if blink else WHITE, 2, center=True)
    return img


def card_audio():
    tr = Track(CARD_S)
    for k, n in enumerate(["C5", "E5", "G5", "C6"]):
        tr.add(0.05 + k * 0.09, tone(freq(n), 0.09, "square", 0.12, 0.25))
    for k in range(8):
        tr.add(0.6 + k * 0.4, tone(freq("C3" if k % 2 == 0 else "G2"), 0.3, "triangle", 0.2))
    return tr.render(CARD_S)


def make_story(reel, out):
    with tempfile.TemporaryDirectory() as tmp:
        card = os.path.join(tmp, "card.mp4")
        write_video((card_frame(i / FPS) for i in range(int(CARD_S * FPS))), card_audio(), card)
        cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", reel, "-i", card, "-filter_complex",
               f"[0:v]trim=0:{CUT_S},setpts=PTS-STARTPTS[v0];[0:a]atrim=0:{CUT_S},asetpts=PTS-STARTPTS,afade=t=out:st={CUT_S - 0.3:.2f}:d=0.3[a0];"
               "[1:v]setpts=PTS-STARTPTS[v1];[1:a]asetpts=PTS-STARTPTS,aresample=44100[a1];"
               "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]",
               "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out]
        subprocess.run(cmd, check=True)
    return out


if __name__ == "__main__":
    print(make_story(sys.argv[1], sys.argv[2]))
