"""Reel fuer @grillbibel (1080x1920, 30 fps, ~14 s, H.264/AAC).

Ablauf (mehrmethodige Rezepte):
  0.0-2.2 s   Aufhaenger: Rezeptname + "X Methoden im Vergleich"
  2.2-7.5 s   Balken: Gesamtdauer je Methode (Gas/Kohle/Dutch Oven ...) waechst nacheinander
  7.5-12.0 s  Schnitt aufs Rezeptfoto mit Cinemagraph-Loop (Dampf oder Glut) + CTA-Text
  12.0-14  s  Schluss: "Vollstaendiges Rezept auf grillbibel.de", Flaeche faehrt hoch

Einmethodige Rezepte (Saucen/Beilagen) ueberspringen den Balken-Teil und bleiben
laenger auf Foto + Cinemagraph.

Ton: wie bei kaufkraft_reel.py rein synthetisch erzeugt (kein Sample-Material).
"""
import argparse
import json
import os
import re
import subprocess
import wave

import grillbibel_render as gr
import numpy as np
from grillbibel_cinemagraph import EmberLoop, SteamLoop, ember_frame, pick_effect, steam_frame
from PIL import Image, ImageDraw

ROOT = gr.ROOT
RECIPES_PATH = gr.RECIPES_PATH
OUT_DIR = os.path.join(ROOT, "assets", "grillbibel_generated")

VIDEO_ENCODE = ["-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-level", "4.1",
                "-b:v", "6M", "-minrate", "6M", "-maxrate", "6M", "-bufsize", "12M",
                "-x264-params", "nal-hrd=cbr:force-cfr=1",
                "-g", "30", "-keyint_min", "30", "-sc_threshold", "0", "-r", "30",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart"]

W, H = 1080, 1920
FPS = 30
CX = W / 2
MARGIN = 90

HOOK_END = 2.2
BARS_END = 7.5
PHOTO_START = 7.2
CTA_START = 12.0
DURATION_MULTI = 14.0
DURATION_SINGLE = 10.0

METHOD_LABELS = {"gas": "Gasgrill", "kohle": "Holzkohlegrill", "dutch": "Dutch Oven"}

INK, MUTED, ACCENT, ACCENT_2 = gr.INK, gr.MUTED, gr.ACCENT, gr.ACCENT_2
CREAM, SURFACE, WHITE = gr.CREAM, gr.SURFACE, gr.WHITE
BAR_BG = (223, 208, 184)


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def ease(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def back_out(t):
    """Ueberschwingen fuer Pop-Effekte (Text/Zahlen springen rein)."""
    t = clamp(t)
    c = 1.9
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def fade(t, start, dur=0.35):
    return ease((t - start) / dur)


def pop(t, start, dur=0.4):
    """0..1, mit kurzem Ueberschwingen - fuer paste_center(..., scale=pop(...))."""
    return back_out((t - start) / dur) if t >= start else 0.0


def lerp(a, b, t):
    return a + (b - a) * t


def parse_duration_minutes(label):
    """'5-8 Std' -> 390, '~45 Min' -> 45, 'max. 4 Std' -> 240 (Mittel bei Bereichen)."""
    if not label:
        return None
    label = re.split(r"[\(（]", label)[0]
    nums = [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:,\d+)?", label)]
    if not nums:
        return None
    value = sum(nums) / len(nums)
    return value * 60 if "Std" in label else value


def text_layer(text, fnt, fill):
    box = fnt.getbbox(text)
    img = Image.new("RGBA", (max(1, box[2] - box[0] + 8), box[3] + 14), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((4 - box[0], 4), text, font=fnt, fill=fill)
    return img


def paste_center(base, layer, cx, y, alpha=1.0, dy=0.0, scale=1.0):
    if alpha <= 0.01 or scale <= 0.01:
        return
    if scale != 1.0:
        layer = layer.resize((max(1, round(layer.width * scale)), max(1, round(layer.height * scale))),
                              Image.BILINEAR)
    if alpha < 1.0:
        layer = layer.copy()
        layer.putalpha(layer.getchannel("A").point(lambda v: round(v * alpha)))
    base.alpha_composite(layer, (round(cx - layer.width / 2), round(y + dy)))


def ken_burns_frame(photo_hi, out_size, frac, zoom_from, zoom_to, anchor_from, anchor_to):
    """Langsamer Zoom/Schwenk ueber ein hochaufgeloestes Standbild (frac: 0..1)."""
    w, h = out_size
    frac = ease(frac)
    zoom = lerp(zoom_from, zoom_to, frac)
    ax = lerp(anchor_from[0], anchor_to[0], frac)
    ay = lerp(anchor_from[1], anchor_to[1], frac)
    src = photo_hi
    cw, ch = src.width / zoom, src.height / zoom
    ratio = w / h
    if cw / ch > ratio:
        cw = ch * ratio
    else:
        ch = cw / ratio
    cx, cy = ax * src.width, ay * src.height
    left = clamp(cx - cw / 2, 0, max(0, src.width - cw))
    top = clamp(cy - ch / 2, 0, max(0, src.height - ch))
    return src.resize((w, h), Image.BILINEAR, box=(left, top, left + cw, top + ch))


class Scene:
    def __init__(self, recipe):
        self.recipe = recipe
        self.methods = recipe["methods"]
        self.multi = len(self.methods) > 1 and self.methods[0].get("method")
        self.duration = DURATION_MULTI if self.multi else DURATION_SINGLE
        self.photo_start = PHOTO_START if self.multi else HOOK_END
        self.cta_start = CTA_START if self.multi else self.duration - 2.0

        d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        maxw = W - 2 * MARGIN
        self.hook_eyebrow = text_layer(recipe["eyebrow"].upper(), gr.font("mono-semi", 38), ACCENT)
        self.hook_title = text_layer(recipe["name"], gr.fit_font(d, recipe["name"], "display", 140, maxw),
                                     INK)
        if self.multi:
            sub = f"{len(self.methods)} METHODEN IM VERGLEICH"
            self.hook_sub = text_layer(sub, gr.font("mono-semi", 34), MUTED)
            self.rows = []
            for m in self.methods:
                mins = parse_duration_minutes(m.get("meta", {}).get("Gesamtdauer"))
                label = METHOD_LABELS.get(m.get("method"), (m.get("method") or "").title())
                if mins:
                    self.rows.append((label, mins, m.get("meta", {}).get("Gesamtdauer", "")))
            self.max_min = max((r[1] for r in self.rows), default=1)

        self.effect = pick_effect(recipe.get("methods_available"))
        self.shots = self._build_shots()

        self.cta_lines = [
            text_layer("VOLLSTÄNDIGES REZEPT", gr.font("display", 76), WHITE),
            text_layer("AUF GRILLBIBEL.DE", gr.font("display", 76), WHITE),
            text_layer(recipe["name"], gr.fit_font(d, recipe["name"], "serif-semi", 48, maxw),
                       (255, 230, 215)),
            text_layer("Link in der Bio", gr.font("mono-semi", 38), WHITE),
        ]

    # Pan/Zoom-Varianten, damit auch ein einzelnes Foto wie mehrere Einstellungen wirkt.
    SHOT_STYLES = [
        ((0.5, 0.42), (0.56, 0.46), 1.0, 1.18),
        ((0.42, 0.55), (0.5, 0.5), 1.05, 1.2),
        ((0.58, 0.4), (0.5, 0.46), 1.0, 1.15),
    ]

    def _build_shots(self):
        images = []
        for m in self.methods:
            path = m.get("image")
            if path and path not in images:
                images.append(path)
        images = images[:3] or [self.methods[0]["image"]]
        if len(images) == 1:
            images = images * 3  # keine zweite Methode vorhanden: 3 Einstellungen desselben Fotos
        elif len(images) == 2:
            images = images + [images[0]]

        total = self.duration - self.photo_start
        n = len(images)
        shot_dur = total / n
        shots = []
        for i, path in enumerate(images):
            photo = gr.cover(gr.load_photo(path), (round(W * 1.3), round(H * 1.3)))
            anchor_from, anchor_to, zf, zt = self.SHOT_STYLES[i % len(self.SHOT_STYLES)]
            loop = (SteamLoop(photo.size, shot_dur) if self.effect == "steam"
                    else EmberLoop(shot_dur))
            shots.append({"photo": photo, "start": i * shot_dur, "dur": shot_dur,
                         "anchor_from": anchor_from, "anchor_to": anchor_to,
                         "zoom_from": zf, "zoom_to": zt, "loop": loop})
        return shots

    def _shot_frame(self, shot, local_t):
        frac = clamp(local_t / shot["dur"])
        if self.effect == "steam":
            effected = steam_frame(shot["photo"], local_t, shot["dur"], shot["loop"])
        else:
            effected = ember_frame(shot["photo"], local_t, shot["dur"], loop=shot["loop"])
        return ken_burns_frame(effected, (W, H), frac, shot["zoom_from"], shot["zoom_to"],
                               shot["anchor_from"], shot["anchor_to"])

    def hook(self, base, t):
        hook_exit = HOOK_END if self.multi else self.photo_start
        if t >= hook_exit + 0.3:
            return
        out = 1 - fade(t, hook_exit - 0.3, 0.3)
        y = 520
        a0 = fade(t, 0.0, 0.3)
        paste_center(base, self.hook_eyebrow, CX, y, a0 * out, dy=(1 - a0) * 20)
        y += self.hook_eyebrow.height + 18
        a1 = min(1.0, fade(t, 0.12, 0.2))
        p1 = pop(t, 0.12, 0.45)
        paste_center(base, self.hook_title, CX, y, a1 * out, scale=max(0.01, p1))
        y += self.hook_title.height + 14
        if self.multi:
            a2 = fade(t, 0.38, 0.3)
            p2 = pop(t, 0.38, 0.4)
            paste_center(base, self.hook_sub, CX, y, a2 * out, scale=max(0.01, p2))

    def bars(self, base, t):
        if not self.multi or t < HOOK_END - 0.3 or t > self.photo_start + 0.3:
            return
        in_a = fade(t, HOOK_END - 0.3, 0.3)
        out_a = 1 - fade(t, self.photo_start - 0.3, 0.3)
        a = min(in_a, out_a)
        if a <= 0.01:
            return
        d = ImageDraw.Draw(base)
        row_h = 190
        top = 900 - (len(self.rows) * row_h) / 2
        label_w = 340
        x_bar = MARGIN + label_w
        max_bar = W - MARGIN - x_bar
        for i, (label, minutes, raw) in enumerate(self.rows):
            start = HOOK_END + 0.25 + i * 0.5
            row_a = fade(t, start, 0.3) * a
            if row_a <= 0.01:
                continue
            y = top + i * row_h
            lf = gr.fit_font(d, label, "serif-semi", 46, label_w - 20)
            layer = text_layer(label, lf, INK)
            paste_center(base, layer, MARGIN + label_w / 2, y + 30, row_a, scale=max(0.01, pop(t, start, 0.4)))
            grow = ease((t - start) / 0.9)
            full = max_bar * minutes / self.max_min
            bar_box = (x_bar, y + 10, x_bar + max_bar, y + 112)
            fill_bg = tuple(list(BAR_BG) + [round(255 * row_a)])
            d.rounded_rectangle(bar_box, 26, fill=fill_bg)
            w = max(44, full * grow)
            fill_fg = tuple(list(ACCENT) + [round(255 * row_a)])
            d.rounded_rectangle((x_bar, y + 10, x_bar + w, y + 112), 26, fill=fill_fg)
            txt = raw
            tf = gr.font("mono-semi", 34)
            tw = d.textlength(txt, font=tf)
            inside = w > tw + 40
            tx = x_bar + w - tw - 24 if inside else x_bar + w + 18
            txt_color = tuple(list(WHITE if inside else INK) + [round(255 * row_a)])
            d.text((tx, y + 40), txt, font=tf, fill=txt_color)

    CUT_CROSSFADE = 0.18

    def photo_layer(self, t):
        if t < self.photo_start - 0.4:
            return None
        pt = max(0.0, t - self.photo_start)
        shot = self.shots[-1]
        for s in self.shots:
            if pt < s["start"] + s["dur"]:
                shot = s
                break
        frame = self._shot_frame(shot, pt - shot["start"])
        # Weicher Schnitt: letzte CUT_CROSSFADE Sekunden mit der naechsten Einstellung ueberblenden.
        idx = self.shots.index(shot)
        if idx + 1 < len(self.shots):
            remaining = (shot["start"] + shot["dur"]) - pt
            if remaining < self.CUT_CROSSFADE:
                nxt = self.shots[idx + 1]
                nxt_frame = self._shot_frame(nxt, 0.0)
                a = 1 - clamp(remaining / self.CUT_CROSSFADE)
                frame = Image.blend(frame, nxt_frame, a)
        return frame.convert("RGBA")

    def cta(self, base, t):
        c = ease((t - self.cta_start) / 0.5)
        if c <= 0:
            return
        d = ImageDraw.Draw(base)
        top = round(H - H * c)
        d.rectangle((0, top, W, H), fill=ACCENT)
        y = top + 420
        for i, layer in enumerate(self.cta_lines):
            start = self.cta_start + 0.3 + i * 0.2
            a = fade(t, start, 0.25)
            p = max(0.01, pop(t, start, 0.45))
            paste_center(base, layer, CX, y, a, scale=p)
            y += layer.height + (18 if i < 2 else 46)

    def frame(self, t):
        base = Image.new("RGBA", (W, H), SURFACE + (255,))
        photo = self.photo_layer(t)
        if photo is not None:
            fade_in = fade(t, self.photo_start - 0.4, 0.4)
            if fade_in < 1.0:
                photo = Image.blend(Image.new("RGB", photo.size, SURFACE), photo.convert("RGB"), fade_in)
            base.paste(photo.convert("RGB"), (0, 0))
            darken = Image.new("RGBA", base.size, (0, 0, 0, round(90 * fade_in)))
            base.alpha_composite(darken)
        self.hook(base, t)
        self.bars(base, t)
        if photo is not None and t >= self.photo_start:
            d = ImageDraw.Draw(base)
            txt = text_layer("→  VOLLSTÄNDIGES REZEPT AUF DER SEITE  ←", gr.font("mono-semi", 32), WHITE)
            a = fade(t, self.photo_start + 0.5)
            paste_center(base, txt, CX, H - 260, a)
        self.cta(base, t)
        return base.convert("RGB")


def synth_audio(duration, n_beats_sections):
    rate = 44100
    n = int(duration * rate)
    out = np.zeros(n)
    t = np.arange(n) / rate

    def pad(freqs, start, end):
        i0, i1 = int(start * rate), int(min(end, duration) * rate)
        if i1 <= i0:
            return
        seg = t[i0:i1] - start
        env = np.minimum(1, seg / 0.8) * np.minimum(1, (end - start - seg) / 0.8)
        sig = sum(np.sin(2 * np.pi * f * seg) for f in freqs)
        out[i0:i1] += 0.04 * env * sig

    pad([98.0, 123.47, 146.83], 0, duration * 0.5)   # G-Dur, warm
    pad([87.31, 110.0, 130.81], duration * 0.45, duration)  # F-Dur

    rng = np.random.default_rng(3)
    noise = rng.standard_normal(int(0.4 * rate))
    env = np.sin(np.linspace(0, np.pi, len(noise))) ** 2
    i = int((duration - 2.0) * rate)
    if i + len(noise) <= n:
        out[i:i + len(noise)] += 0.05 * noise * env

    out *= np.minimum(1, (n - np.arange(n)) / (0.6 * rate))
    peak = np.max(np.abs(out)) or 1
    return (out / peak * 0.8 * 32767).astype(np.int16)


def write_wav(path, samples):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(samples.tobytes())


def render_reel(slug, method_name=None, out_path=None):
    with open(RECIPES_PATH, encoding="utf-8") as f:
        recipes = {r["slug"]: r for r in json.load(f)["recipes"]}
    recipe = recipes[slug]
    methods = recipe["methods"]
    if method_name:
        chosen = next(m for m in methods if m.get("method") == method_name)
        recipe = {**recipe, "methods": [chosen] + [m for m in methods if m is not chosen]}
    scene = Scene(recipe)

    out_dir = os.path.join(OUT_DIR, slug)
    os.makedirs(out_dir, exist_ok=True)
    out_path = out_path or os.path.join(out_dir, "reel.mp4")
    audio_path = os.path.join(out_dir, "_reel_audio.wav")
    write_wav(audio_path, synth_audio(scene.duration, None))

    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", audio_path, "-map", "0:v", "-map", "1:a",
           "-af", f"afade=t=in:d=0.3,afade=t=out:st={scene.duration - 1}:d=1",
           "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000",
           "-t", str(scene.duration)] + VIDEO_ENCODE + [out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(int(scene.duration * FPS)):
        proc.stdin.write(scene.frame(i / FPS).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg fehlgeschlagen")
    os.remove(audio_path)
    return out_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("slug")
    parser.add_argument("--method", default=None)
    args = parser.parse_args()
    print(render_reel(args.slug, args.method))


if __name__ == "__main__":
    main()
