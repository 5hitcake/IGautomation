"""Quiz-Reel fuer @kaufkraft.check: "Rate den Preis" (1080x1920, 30 fps, ~17 s).

Die Wiedergabedauer lag bei ~3 s: Die Leute wischten weg, bevor etwas passierte. Das Quiz gibt
ihnen sofort etwas zu tun (mitraten) und einen Grund, bis zur Aufloesung zu bleiben.

  0.0-1.1 s  "Rate mal: <Produkt> - Was kostete das 2001?" + drei Antworten A/B/C
  1.2-4.2 s  Countdown 3-2-1
  4.3 s      Aufloesung: richtige Antwort gruen, die anderen verblassen
  5.6-6.2 s  Uebergang zum bekannten Teil
  ab 6.2 s   wie das normale Produkt-Reel: Balken 2001/2010/heute, Prozentwert, Schluss
             (Schluss fragt "Hast du richtig getippt? Schreib A, B oder C")

Die beiden falschen Antworten sind plausible Preise (ca. -35 % und +45 %), die Position der
richtigen Antwort haengt vom Produkt ab (immer gleich fuer dasselbe Produkt, aber nicht immer B).
"""
import hashlib
import os
import subprocess
import tempfile

import kaufkraft_reel as kreel
import kaufkraft_render as kr
import numpy as np
from kaufkraft_reel import (
    CREAM,
    FPS,
    GOLD,
    GREEN,
    INK,
    MUTED,
    NAVY,
    WHITE,
    H,
    W,
    clamp,
    ease,
    fade,
    paste_center,
    text_layer,
)
from PIL import Image, ImageDraw

SHIFT = 3.0          # ab Q_END laeuft das normale Reel mit Zeit t - SHIFT
Q_END = 6.2
DURATION = kreel.DURATION + SHIFT  # 17 s
THUMB_OFFSET_MS = 1100             # Titelbild: Frage + drei Antworten, noch ohne Aufloesung
COUNT_START, REVEAL = 1.2, 4.3
OUT_START = 5.6
PHOTO_QUIZ = (kreel.MARGIN_L + 150, 620, W - kreel.MARGIN_R - 150, 960)
PHOTO_SMALL = (kreel.MARGIN_L + 110, 290, W - kreel.MARGIN_R - 110, 660)
OPT_TOP, OPT_H, OPT_GAP = 1010, 118, 22
LETTERS = "ABC"
GREEN_BG = (226, 244, 233)


def quiz_options(product_id, correct):
    """Drei Antworten [(Preis, richtig?)], richtige Position fest pro Produkt.
    Die falschen Preise haben dieselbe "krumme" Optik wie der echte (keine x,x9-Preise),
    damit man die Loesung nicht an den Cent-Betraegen erkennt."""
    h = int(hashlib.md5(product_id.encode()).hexdigest(), 16)
    low = round(correct * (0.62 + (h % 7) / 100), 2)
    high = round(correct * (1.38 + (h // 7 % 9) / 100), 2)
    pos = h % 3
    wrong = [low, high] if pos != 0 else [high, low]
    opts = [(p, False) for p in wrong]
    opts.insert(pos, (correct, True))
    return opts


class QuizScene(kreel.Scene):
    def __init__(self, product, prices, photo_path, fmt_eur, fmt_pct):
        super().__init__(product, prices, photo_path, fmt_eur, fmt_pct)
        self.options = quiz_options(product["id"], prices["2001"])
        # Schluss: zum Mitraten passende Frage statt "Hättest du das gedacht?"
        tail = [(text_layer("Hast du richtig getippt?", kr.font("semi", 54), GOLD), 14),
                (text_layer("Schreib A, B oder C in die Kommentare", kr.font("regular", 42),
                            (200, 207, 220)), 70),
                (text_layer("Folge @kaufkraft.check", kr.font("bold", 50), WHITE), 0)]
        self.cta = self.cta[:2] + tail if len(self.cta) > 3 else tail
        d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        maxw = W - kreel.MARGIN_L - kreel.MARGIN_R
        self.q_title = [
            text_layer("Rate mal:", kr.font("semi", 56), MUTED),
            text_layer(product["name"], kr.fit_font(d, product["name"], "bold", 104, maxw), NAVY),
            text_layer(f"Was kostete das 2001? ({product['amount']})",
                       kr.fit_font(d, f"Was kostete das 2001? ({product['amount']})", "semi", 54, maxw), INK),
        ]

    def option(self, base, i, price, right, t):
        a = fade(t, 0.35 + i * 0.2, 0.25)
        if a <= 0:
            return
        if t >= OUT_START:
            a *= 1 - fade(t, OUT_START, 0.45)
        revealed = t >= REVEAL
        if revealed and not right:
            a *= 0.35
        layer = Image.new("RGBA", (W, OPT_H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        x0, x1 = kreel.MARGIN_L, W - kreel.MARGIN_R
        fill = GREEN_BG if revealed and right else WHITE
        edge = GREEN if revealed and right else (220, 212, 198)
        d.rounded_rectangle((x0, 0, x1, OPT_H - 1), 30, fill=fill, outline=edge, width=4)
        r = 36
        cy = OPT_H / 2
        d.ellipse((x0 + 26, cy - r, x0 + 26 + 2 * r, cy + r), fill=GREEN if revealed and right else NAVY)
        d.text((x0 + 26 + r, cy), LETTERS[i], font=kr.font("bold", 40), fill=WHITE, anchor="mm")
        d.text((x0 + 130, cy), self.fmt_eur(price), font=kr.font("bold", 56), fill=INK, anchor="lm")
        if revealed and right:
            d.text((x1 - 30, cy), "richtig!", font=kr.font("bold", 40), fill=GREEN, anchor="rm")
        pop = kreel.back_out((t - REVEAL) / 0.35) if revealed and right and t < REVEAL + 0.35 else 1.0
        if pop != 1.0:
            layer = layer.resize((max(1, round(W * pop)), max(1, round(OPT_H * pop))), Image.BILINEAR)
        if a < 1:
            layer.putalpha(layer.getchannel("A").point(lambda v: round(v * a)))
        y = OPT_TOP + i * (OPT_H + OPT_GAP) - (layer.height - OPT_H) / 2
        base.alpha_composite(layer, (round((W - layer.width) / 2), round(y)))

    def countdown(self, base, t):
        if not (COUNT_START <= t < REVEAL):
            return
        k = t - COUNT_START
        num = 3 - int(k)
        frac = k - int(k)
        cx, cy, r = PHOTO_QUIZ[2], PHOTO_QUIZ[3] - 70, 78  # rechte untere Ecke des Fotos
        d = ImageDraw.Draw(base)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GOLD)
        ring = (cx - r - 10, cy - r - 10, cx + r + 10, cy + r + 10)
        d.arc(ring, -90, -90 + 360 * (1 - frac), fill=NAVY, width=10)
        size = round(96 * (1 + 0.25 * (1 - ease(frac / 0.25))))
        d.text((cx, cy + 2), str(max(num, 1)), font=kr.font("bold", size), fill=NAVY, anchor="mm")

    def frame(self, t):
        if t >= Q_END:
            return super().frame(t - SHIFT)
        base = Image.new("RGBA", (W, H), CREAM + (255,))
        self.brand(base)
        m = ease((t - OUT_START) / (Q_END - OUT_START))
        box = kreel.lerp_box(PHOTO_QUIZ, PHOTO_SMALL, m)
        self.photo_at(base, box, 1.0 + 0.03 * clamp(t / Q_END))
        out = 1 - fade(t, OUT_START, 0.35)
        y = 290
        for i, layer in enumerate(self.q_title):
            show = 1.0 if i < 2 else fade(t, 0.15, 0.25)
            paste_center(base, layer, self.cx, y, show * out)
            y += layer.height + 6
        for i, (price, right) in enumerate(self.options):
            self.option(base, i, price, right, t)
        self.countdown(base, t)
        return base.convert("RGB")


def synth_audio(rows):
    rate = kreel.RATE
    n = int(DURATION * rate)
    out = np.zeros(n)
    t = np.arange(n) / rate

    def add(sig, at):
        i = int(at * rate)
        sig = sig[: max(0, n - i)]
        out[i:i + len(sig)] += sig

    def pad(freqs, start, end, vol=0.035):
        i0, i1 = int(start * rate), int(min(end, DURATION) * rate)
        seg = t[i0:i1] - start
        env = np.minimum(1, seg / 0.6) * np.minimum(1, (end - start - seg) / 0.8)
        sig = sum(np.sin(2 * np.pi * f * seg) + 0.3 * np.sin(2 * np.pi * 2 * f * seg) for f in freqs)
        out[i0:i1] += vol * env * (1 + 0.15 * np.sin(np.pi * seg)) * sig

    pad([146.83, 174.61, 220.0], 0, REVEAL + 0.2)          # d-Moll: Spannung beim Raten
    pad([130.81, 164.81, 196.0], REVEAL, 9.8)               # C-Dur nach der Aufloesung
    pad([110.0, 130.81, 164.81], 9.4, 12.9)
    pad([87.31, 130.81, 174.61], 12.5, DURATION)
    k = np.arange(int(0.25 * rate)) / rate
    kick = 0.25 * np.sin(2 * np.pi * (55 + 60 * np.exp(-k * 30)) * k) * np.exp(-k * 14)
    b = REVEAL
    while b < DURATION - 0.3:
        add(kick, b)
        b += 0.6
    for s in range(3):  # Countdown: Holzblock-Ticks
        add(kreel._tone(880, 0.12, 0.35, 40) + kreel._tone(1320, 0.12, 0.15, 60), COUNT_START + s)
    add(kreel._tone(784, 1.2, 0.25, 3) + kreel._tone(1046.5, 1.2, 0.22, 3)
        + kreel._tone(1318.5, 1.2, 0.18, 3.5), REVEAL)   # Aufloesung: Dur-Akkord
    for i in range(len(rows)):
        for j in range(10):
            add(kreel._tone(1800 + 120 * j + 200 * i, 0.03, 0.10, 120),
                kreel.ROW_STARTS[i] + SHIFT + j * kreel.ROW_GROW / 10)
    add(kreel._tone(1046.5, 1.4, 0.22, 3.5) + kreel._tone(1568.0, 1.4, 0.12, 4.0), kreel.PCT_START + SHIFT)
    noise = np.random.default_rng(1).standard_normal(int(0.5 * rate))
    add(0.06 * noise * np.sin(np.linspace(0, np.pi, len(noise))) ** 2, kreel.CTA_START + SHIFT - 0.05)
    out *= np.minimum(1, (n - np.arange(n)) / (0.8 * rate))
    peak = np.max(np.abs(out)) or 1
    return (out / peak * 0.8 * 32767).astype(np.int16)


def render_quiz_reel(product, prices, photo_path, out_path, fmt_eur, fmt_pct, music=None):
    scene = QuizScene(product, prices, photo_path, fmt_eur, fmt_pct)
    with tempfile.TemporaryDirectory() as tmp:
        audio = music
        if not audio:
            audio = os.path.join(tmp, "ton.wav")
            kreel.write_wav(audio, synth_audio(scene.rows))
        cmd = ["ffmpeg", "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-i", audio, "-map", "0:v", "-map", "1:a",
               "-af", f"afade=t=in:d=0.3,afade=t=out:st={DURATION - 1}:d=1",
               "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000",
               "-t", str(DURATION)] + kreel.VIDEO_ENCODE + [out_path]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i in range(int(DURATION * FPS)):
            proc.stdin.write(scene.frame(i / FPS).tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg fehlgeschlagen")
    return out_path


def render_still(product, prices, photo_path, out_path, fmt_eur, fmt_pct, t):
    QuizScene(product, prices, photo_path, fmt_eur, fmt_pct).frame(t).save(out_path, "JPEG", quality=90)
    return out_path
