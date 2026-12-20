"""Swipe-Karussell-Grafiken fuer @grillbibel (1080x1350, Instagram-Hochformat).

Baut aus einem Rezept-Eintrag (content/grillbibel_recipes.json) eine Folge von
Slides: Titel -> Zutaten -> Schritte (mehrere Karten) -> Call-to-Action.

Nutzung:
  python scripts/grillbibel_render.py <slug> [--method gas]
  (ohne --method wird die erste verfuegbare Methode genommen; Rezepte ohne
  Methoden-Auswahl ignorieren das Flag)
"""
import argparse
import json
import os
import textwrap

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
FONTS_DIR = os.path.join(ROOT, "assets", "fonts")
RECIPES_PATH = os.path.join(ROOT, "content", "grillbibel_recipes.json")
GRILLBIBEL_SITE_IMG_DIR = "/home/user/grillbibel"  # Rezeptfotos liegen im Website-Repo
OUT_DIR = os.path.join(ROOT, "assets", "grillbibel_generated")

W, H = 1080, 1350

# Markenfarben (aus grillbibel/index.html, Light-Theme)
CREAM = (233, 220, 199)
SURFACE = (255, 248, 236)
INK = (43, 29, 16)
MUTED = (122, 102, 80)
ACCENT = (193, 68, 14)      # Glut-Orange
ACCENT_2 = (76, 122, 94)    # Salbei-Gruen
WHITE = (255, 255, 255)
HANDLE = "@grillbibel  ·  grillbibel.de"


def font(weight, size):
    name = {
        "display": "BebasNeue-Regular.ttf",
        "mono": "IBMPlexMono-Regular.ttf",
        "mono-semi": "IBMPlexMono-SemiBold.ttf",
        "serif": "SourceSerif4-Regular.ttf",
        "serif-semi": "SourceSerif4-SemiBold.ttf",
    }[weight]
    return ImageFont.truetype(os.path.join(FONTS_DIR, name), size)


def text_center(draw, x_center, y, text, fnt, fill):
    w = draw.textlength(text, font=fnt)
    draw.text((x_center - w / 2, y), text, font=fnt, fill=fill)
    return w


def fit_font(draw, text, weight, max_size, max_width, min_size=26):
    size = max_size
    while size > min_size and draw.textlength(text, font=font(weight, size)) > max_width:
        size -= 2
    return font(weight, size)


def cover(img, size):
    sw, sh = img.size
    tw, th = size
    scale = max(tw / sw, th / sh)
    img = img.resize((round(sw * scale), round(sh * scale)), Image.LANCZOS)
    left = (img.width - tw) // 2
    top = (img.height - th) // 2
    return img.crop((left, top, left + tw, top + th))


def rounded_paste(base, img, box, radius):
    x0, y0, x1, y1 = box
    img = cover(img, (x1 - x0, y1 - y0))
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width, img.height), radius, fill=255)
    shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((x0 + 6, y0 + 14, x1 + 6, y1 + 14), radius, fill=(0, 0, 0, 70))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    base.alpha_composite(shadow)
    base.paste(img, (x0, y0), mask)


def darken_overlay(base, box, radius, opacity=140, top_opacity=170, top_frac=0.3):
    """Vignette: dunkel oben (fuer Eyebrow/Titel-Text) UND unten (fuer Tiefe/Pills),
    heller in der Bildmitte."""
    x0, y0, x1, y1 = box
    height = y1 - y0
    grad = Image.new("L", (1, height), 0)
    top_h = int(height * top_frac)
    for yy in range(height):
        if yy < top_h:
            v = top_opacity * (1 - yy / top_h) ** 1.2
        else:
            frac = (yy - top_h) / max(height - top_h, 1)
            v = opacity * frac ** 1.4
        grad.putpixel((0, yy), int(v))
    grad = grad.resize((x1 - x0, height))
    mask = Image.new("L", (x1 - x0, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, x1 - x0, height), radius, fill=255)
    shade = Image.new("RGBA", (x1 - x0, height), (0, 0, 0, 0))
    shade.putalpha(Image.composite(grad, Image.new("L", grad.size, 0), mask))
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    overlay.paste(shade, (x0, y0))
    base.alpha_composite(overlay)


def pill(draw, x_center, y, text, fnt, fg, bg, pad_x=28, pad_y=12):
    w = draw.textlength(text, font=fnt)
    asc, desc = fnt.getmetrics()
    h = asc + desc
    box = (x_center - w / 2 - pad_x, y, x_center + w / 2 + pad_x, y + h + 2 * pad_y)
    draw.rounded_rectangle(box, radius=(h + 2 * pad_y) / 2, fill=bg)
    draw.text((x_center - w / 2, y + pad_y - 2), text, font=fnt, fill=fg)
    return box


def footer(draw, page_label):
    draw.text((60, H - 72), HANDLE, font=font("mono", 24), fill=MUTED)
    pw = draw.textlength(page_label, font=font("mono-semi", 24))
    draw.text((W - 60 - pw, H - 72), page_label, font=font("mono-semi", 24), fill=ACCENT)


def wrapped_lines(draw, text, fnt, max_width):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=fnt) <= max_width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def load_photo(rel_path):
    path = os.path.join(GRILLBIBEL_SITE_IMG_DIR, rel_path)
    if os.path.exists(path):
        return Image.open(path).convert("RGB")
    return Image.new("RGB", (900, 600), ACCENT)


def slide_title(recipe, method, page_label, n_pages):
    base = Image.new("RGBA", (W, H), CREAM + (255,))
    draw = ImageDraw.Draw(base)
    photo = load_photo(method["image"])
    rounded_paste(base, photo, (0, 0, W, 980), 0)
    darken_overlay(base, (0, 0, W, 980), 0, opacity=170)
    draw = ImageDraw.Draw(base)

    draw.text((60, 70), recipe["eyebrow"].upper(), font=font("mono-semi", 28), fill=(255, 185, 143))
    title_font = fit_font(draw, recipe["name"], "display", 140, W - 120, min_size=70)
    lines = wrapped_lines(draw, recipe["name"], title_font, W - 120)
    y = 120
    for line in lines:
        draw.text((58, y), line, font=title_font, fill=WHITE)
        y += title_font.size + 4

    # Stat-Pills (Dauer, Schwierigkeit, Methode) unten auf dem Foto
    stats = []
    meta = method.get("meta", {})
    for key in ("Gesamtdauer", "Aktive Arbeit", "Kerntemperatur"):
        if meta.get(key):
            stats.append(f"{key}: {meta[key]}")
    if not stats:
        stats.append(recipe.get("duration_label", ""))
    px = 60
    py = 870
    for s in stats[:2]:
        box = pill(draw, px + draw.textlength(s, font=font("mono-semi", 26)) / 2 + 28, py, s,
                   font("mono-semi", 26), INK, (255, 255, 255, 235))
        px = box[2] + 16

    # Unterer Bereich: Teaser-Text + swipe hint
    draw.rectangle((0, 980, W, H), fill=SURFACE)
    dek_font = font("serif", 34)
    lines = wrapped_lines(draw, recipe["description"], dek_font, W - 120)[:3]
    y = 1030
    for line in lines:
        draw.text((60, y), line, font=dek_font, fill=INK)
        y += 46
    text_center(draw, W / 2, H - 150, "→  JETZT SWIPEN FÜR DAS REZEPT  →", font("mono-semi", 26), ACCENT)
    footer(draw, page_label if n_pages else "")
    return base


def slide_ingredients(recipe, method, page_label):
    base = Image.new("RGBA", (W, H), SURFACE + (255,))
    draw = ImageDraw.Draw(base)
    draw.rectangle((0, 0, W, 190), fill=ACCENT)
    draw.text((60, 55), "ZUTATEN", font=font("display", 90), fill=WHITE)
    draw.text((62, 150), recipe["name"], font=font("mono", 24), fill=(255, 220, 200))

    items = method.get("ingredients", [])
    max_width = W - 170
    avail_height = (H - 140) - 250
    size = 36
    while size >= 22:
        item_font = font("serif-semi", size)
        total_h = sum(len(wrapped_lines(draw, it, item_font, max_width)) * (size + 6) + 18 for it in items)
        if total_h <= avail_height or size == 22:
            break
        size -= 2
    y = 250
    for it in items:
        draw.ellipse((60, y + 10, 84, y + 34), fill=ACCENT_2)
        lines = wrapped_lines(draw, it, item_font, max_width)
        yy = y
        for line in lines:
            draw.text((104, yy), line, font=item_font, fill=INK)
            yy += item_font.size + 6
        y = yy + 18
    footer(draw, page_label)
    return base


def fit_step_block(draw, step, max_width, max_height, start_size=32, min_size=20):
    """Waehlt die groesste Schriftgroesse, bei der Titel + voller Fliesstext (ohne
    Abschneiden) in max_height passen. Faellt bei sehr langen Texten auf min_size
    zurueck (dann notfalls doch mit Ellipse)."""
    size = start_size
    while size >= min_size:
        step_font = font("serif", size)
        title_font = font("serif-semi", size + 6)
        body_lines = wrapped_lines(draw, step["body"], step_font, max_width)
        title_lines = wrapped_lines(draw, step["title"], title_font, max_width)
        height = len(title_lines) * (title_font.size + 4) + 10 + len(body_lines) * (step_font.size + 6)
        if height <= max_height or size == min_size:
            return title_font, step_font, title_lines, body_lines
        size -= 2


def slide_steps(recipe, steps_chunk, page_label, chunk_idx, chunk_total):
    base = Image.new("RGBA", (W, H), SURFACE + (255,))
    draw = ImageDraw.Draw(base)
    draw.rectangle((0, 0, W, 190), fill=INK)
    label = "SO GEHT'S" if chunk_idx == 0 else f"SO GEHT'S ({chunk_idx + 1}/{chunk_total})"
    draw.text((60, 55), label, font=font("display", 78), fill=WHITE)
    draw.text((62, 150), recipe["name"], font=font("mono", 24), fill=(220, 210, 195))

    top, bottom = 250, H - 140
    per_step_h = (bottom - top) / len(steps_chunk)
    y = top
    circle_d = 60
    tx = 60 + circle_d + 24
    for i, step in enumerate(steps_chunk, start=1):
        draw.ellipse((60, y, 60 + circle_d, y + circle_d), fill=ACCENT)
        text_center(draw, 60 + circle_d / 2, y + 10, str(i), font("mono-semi", 30), WHITE)
        title_font, step_font, title_lines, body_lines = fit_step_block(
            draw, step, W - tx - 60, per_step_h - 20)
        yy = y - 4
        for line in title_lines:
            draw.text((tx, yy), line, font=title_font, fill=INK)
            yy += title_font.size + 4
        yy += 10
        for line in body_lines:
            draw.text((tx, yy), line, font=step_font, fill=MUTED)
            yy += step_font.size + 6
        y += per_step_h
    footer(draw, page_label)
    return base


def draw_flame(draw, cx, cy, scale, fill):
    """Einfaches Flammen-Icon aus Kurvenpunkten (keine Emoji-Glyphen noetig)."""
    pts = [
        (cx, cy - 95), (cx + 46, cy - 40), (cx + 50, cy + 10),
        (cx + 30, cy + 55), (cx + 44, cy + 20), (cx + 34, cy + 70),
        (cx, cy + 95), (cx - 34, cy + 70), (cx - 44, cy + 20),
        (cx - 30, cy + 55), (cx - 50, cy + 10), (cx - 46, cy - 40),
    ]
    pts = [(cx + (x - cx) * scale, cy + (y - cy) * scale) for x, y in pts]
    draw.polygon(pts, fill=fill)


def slide_cta(recipe, page_label):
    base = Image.new("RGBA", (W, H), ACCENT + (255,))
    draw = ImageDraw.Draw(base)
    draw.ellipse((W / 2 - 90, 220, W / 2 + 90, 400), fill=WHITE)
    draw_flame(draw, W / 2, 310, 0.62, ACCENT)
    text_center(draw, W / 2, 470, "VOLLSTÄNDIGES REZEPT", font("display", 72), WHITE)
    text_center(draw, W / 2, 560, "AUF GRILLBIBEL.DE", font("display", 72), WHITE)
    line = recipe["name"]
    lf = fit_font(draw, line, "serif-semi", 44, W - 160)
    text_center(draw, W / 2, 700, line, lf, (255, 230, 215))
    text_center(draw, W / 2, 900, "Link in der Bio", font("mono-semi", 34), WHITE)
    text_center(draw, W / 2, 960, "oder Rezepte selbst einreichen →", font("mono", 26), (255, 230, 215))
    footer(draw, page_label)
    return base


def chunk(lst, size):
    for i in range(0, len(lst), size):
        yield lst[i:i + size]


def build_carousel(slug, method_name=None):
    with open(RECIPES_PATH, encoding="utf-8") as f:
        recipes = {r["slug"]: r for r in json.load(f)["recipes"]}
    recipe = recipes[slug]
    methods = recipe["methods"]
    if method_name:
        method = next(m for m in methods if m.get("method") == method_name)
    else:
        method = methods[0]

    slides = []
    slides.append(slide_title(recipe, method, "", len(methods) > 1))

    steps = method.get("ingredients") and method.get("steps") or []
    step_chunks = list(chunk(steps, 2)) or [[]]
    total_pages = 2 + len(step_chunks) + 1  # titel, zutaten, schritte..., cta

    def pg(n):
        return f"{n}/{total_pages}"

    slides[0] = slide_title(recipe, method, pg(1), len(methods) > 1)
    slides.append(slide_ingredients(recipe, method, pg(2)))
    for i, c in enumerate(step_chunks):
        slides.append(slide_steps(recipe, c, pg(3 + i), i, len(step_chunks)))
    slides.append(slide_cta(recipe, pg(total_pages)))

    out_dir = os.path.join(OUT_DIR, slug)
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for i, s in enumerate(slides, start=1):
        p = os.path.join(out_dir, f"slide_{i}.jpg")
        s.convert("RGB").save(p, "JPEG", quality=92)
        paths.append(p)
    return paths


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("slug")
    parser.add_argument("--method", default=None)
    args = parser.parse_args()
    paths = build_carousel(args.slug, args.method)
    for p in paths:
        print(p)


if __name__ == "__main__":
    main()
