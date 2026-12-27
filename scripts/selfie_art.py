"""Personalisiertes Fadenbild aus einem Selfie.

  1. Foto laden (Handy-Drehung beachten), Gesicht finden (OpenCV), quadratischen Ausschnitt um
     Kopf + Bart/Haare legen.
  2. Hintergrund entfernen (rembg, lokal - das Gesicht selbst wird NICHT von einer KI veraendert),
     auf weissen Grund setzen, lokalen Kontrast anheben.
  3. Fadenbild rechnen (string_art.style_portrait, Preset "selfie") und ausgeben:
       <name>.mp4            Reel mit Ton (Tisch, Platte, Naegel, Faden)
       <name>_tisch.jpg      fertiges Bild auf dem Holztisch (quadratisch)
       <name>_platte.png     nur die Holzplatte (rund oder eckig), transparenter Hintergrund

Datenschutz: Eingangsfoto und Ergebnisse werden nur im angegebenen Ordner abgelegt; der Workflow
loescht sie nach dem Versand und speichert nichts im Repo.

Nutzung:
  python scripts/selfie_art.py --photo selfie.jpg --out /tmp/auftrag --shape circle --panel panel_white
"""

import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import string_art as sa  # noqa: E402

PANELS = {"weiss": "panel_white", "white": "panel_white",
          "natur": "panel_natural", "natural": "panel_natural"}
SHAPES = {"kreis": "circle", "rund": "circle", "circle": "circle", "quadrat": "square", "eckig": "square",
          "viereck": "square", "square": "square"}


def parse_options(text):
    """'kreis weiss' / 'quadrat natur' -> (shape, panel). Unbekanntes wird ignoriert."""
    shape, panel = "circle", "panel_white"
    for word in (text or "").lower().replace(",", " ").split():
        shape = SHAPES.get(word, shape)
        panel = PANELS.get(word, panel)
    return shape, panel


def find_face(img):
    """Groesstes Gesicht (x, y, w, h) im Bild oder None."""
    import cv2

    g = np.asarray(img.convert("L"))
    scale = 800 / max(g.shape)
    small = cv2.resize(g, None, fx=scale, fy=scale) if scale < 1 else g
    scale = min(scale, 1.0)
    det = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))
    faces = det.detectMultiScale(cv2.equalizeHist(small), scaleFactor=1.1, minNeighbors=6, minSize=(60, 60))
    if len(faces) == 0:
        return None
    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
    return x / scale, y / scale, w / scale, h / scale


CROP_FACTOR = 1.5  # Gesicht fuellt das Bild wie bei den Insta-Portraets: Augen klar erkennbar
EYE_WEIGHT = 3.0   # Augen zaehlen beim Faden-Auswaehlen staerker (nur Bewertung)
EYE_DETAIL, EYE_LIFT = 1.2, 25


def face_weight(size, face_box):
    """Gewichtung im Ausschnitt: Gesicht (Augen, Nase, Mund) wichtiger, Kleidung unten unwichtiger."""
    n = size
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    w = np.ones((n, n), np.float32)
    if face_box is None:
        return w
    fx, fy, fw, fh = face_box
    cx, cy = fx + fw / 2, fy + fh * 0.5
    g = np.exp(-(((xx - cx) / (fw * 0.55)) ** 2 + ((yy - cy) / (fh * 0.6)) ** 2))
    w += 0.45 * g
    chin = fy + fh * 1.35  # unterhalb von Kinn/Bartansatz langsam ausblenden
    fade = np.clip(1 - (yy - chin) / (n * 0.35), 0.35, 1)
    return w * np.where(yy > chin, fade, 1)


def eye_mask(size, face_box):
    """Weiche Maske (0..1) ueber beiden Augen; Lage aus dem Gesichtsrahmen geschaetzt."""
    if face_box is None:
        return np.zeros((size, size), np.float32)
    fx, fy, fw, fh = face_box
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    cy = fy + fh * 0.42
    m = sum(np.exp(-(((xx - (fx + fw * ex)) / (fw * 0.13)) ** 2 + ((yy - cy) / (fh * 0.075)) ** 2))
            for ex in (0.31, 0.69))
    return np.clip(m, 0, 1).astype(np.float32)


def eye_detail(gray, face_box):
    """Augen klar machen: Augenweiss und Lider heller, Iris und Wimpernlinie bleiben dunkel.
    Sonst verschmelzen Brauen, Augenhoehle und Auge zu einem dunklen Balken ("Sonnenbrille")."""
    import cv2

    if face_box is None:
        return gray
    g = gray.astype(np.float32)
    m = eye_mask(g.shape[0], face_box)
    hp = g - cv2.GaussianBlur(g, (0, 0), max(1.0, face_box[2] * 0.03))
    return np.clip(g + m * (EYE_DETAIL * hp + EYE_LIFT), 0, 255).astype(np.uint8)


def crop_square(img, face):
    W, H = img.size
    if face is None:  # kein Gesicht gefunden: mittiges Quadrat, etwas oberhalb der Mitte
        side = min(W, H)
        cx, cy = W / 2, H * 0.45
    else:
        x, y, w, h = face
        side = min(max(W, H), h * CROP_FACTOR)  # Kopf, Haare und Bart; wenig Kleidung
        cx, cy = x + w / 2, y + h * 0.58
    side = min(side, W, H)
    x0 = int(max(0, min(W - side, cx - side / 2)))
    y0 = int(max(0, min(H - side, cy - side / 2)))
    out = img.crop((x0, y0, x0 + int(side), y0 + int(side)))
    out.info["offset"] = (x0, y0)
    return out


def remove_background(img):
    """Person freistellen und auf Weiss setzen (rembg, laeuft lokal)."""
    from rembg import new_session, remove

    session = new_session("u2net_human_seg")
    cut = remove(img.convert("RGB"), session=session)
    white = Image.new("RGBA", cut.size, (255, 255, 255, 255))
    white.alpha_composite(cut)
    return white.convert("RGB")


def check_photo(img, face=None):
    """Foto-Check vor dem Rendern. Liefert (Hinweise, Messwerte); leere Hinweise = alles gut.
    Grenzwerte grob nach Erfahrung mit Handyfotos: Fadenbilder leben von dunklen Stellen
    (Augen, Brauen, Schatten) - flache, helle oder kleine Gesichter werden schwer erkennbar."""
    import cv2

    tips = []
    W, H = img.size
    gray = np.asarray(img.convert("L"))
    m = {"aufloesung": min(W, H)}
    if min(W, H) < 600:
        tips.append("📏 Geringe Auflösung – ein größeres Originalfoto wird schärfer.")
    face = face if face is not None else find_face(img)
    if face is None:
        tips.append("🙂 Kein frontales Gesicht erkannt – Kopf gerade zur Kamera drehen.")
        return tips, m
    x, y, w, h = (int(v) for v in face)
    f = gray[max(0, y):y + h, max(0, x):x + w]
    m["gesicht_anteil"] = round(h / min(W, H), 2)
    m["helligkeit"] = round(float(f.mean()))
    m["kontrast"] = round(float(f.std()))
    small = cv2.resize(f, (256, 256))
    m["schaerfe"] = round(float(cv2.Laplacian(small, cv2.CV_64F).var()))
    around = np.concatenate([gray[:, :max(1, x)].ravel(), gray[:, min(W - 1, x + w):].ravel()])
    m["umgebung"] = round(float(around.mean()))
    if m["gesicht_anteil"] < 0.25:
        tips.append("🔍 Gesicht ist klein im Bild – näher ran, das Gesicht sollte das Foto füllen.")
    if m["helligkeit"] < 70:
        tips.append("🌙 Gesicht zu dunkel – bei Tageslicht oder mit Licht von vorn fotografieren.")
    elif m["helligkeit"] > 205:
        tips.append("☀️ Gesicht überbelichtet – weniger direktes Licht.")
    if m["umgebung"] - m["helligkeit"] > 45:
        tips.append("🌅 Gegenlicht – Licht sollte von vorn oder von der Seite kommen, nicht von hinten.")
    if m["kontrast"] < 45:
        tips.append("🌫️ Gesicht wirkt flach/kontrastarm – seitliches Licht gibt mehr Tiefe.")
    if m["schaerfe"] < 150:
        tips.append("📷 Foto ist unscharf – Kamera ruhig halten, auf das Gesicht scharfstellen.")
    eyes = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_eye.xml"))
    upper = cv2.equalizeHist(cv2.resize(f[: int(h * 0.6)], (256, 154)))
    found = eyes.detectMultiScale(upper, 1.1, 6, minSize=(18, 18))
    m["augen"] = int(len(found))
    if m["augen"] < 2:
        tips.append("👀 Augen schlecht erkennbar (geschlossen, Sonnenbrille, Schatten?) – "
                    "Augen offen, in die Kamera.")
    else:
        # Kopf gedreht? Dann liegt die Mitte zwischen den Augen deutlich neben der Gesichtsmitte.
        two = sorted(found, key=lambda e: e[2] * e[3], reverse=True)[:2]
        mid = np.mean([ex + ew / 2 for ex, ey, ew, eh in two]) / 256
        m["augen_versatz"] = round(float(abs(mid - 0.5)), 2)
        if m["augen_versatz"] > 0.08:
            tips.append("↪️ Kopf ist zur Seite gedreht – frontal in die Kamera schauen wirkt deutlich besser.")
    return tips, m


def check_text(tips):
    if not tips:
        return "📋 Foto-Check: ✅ Gut geeignet."
    return "📋 Foto-Check: das Ergebnis kann schwächer werden:\n" + "\n".join(f"• {t}" for t in tips)


def find_profile(img):
    """Gesicht im Halbprofil (Haar-Profil-Detektor, beide Blickrichtungen) - Ersatz fuer find_face."""
    import cv2

    g = np.asarray(img.convert("L"))
    scale = min(1.0, 800 / max(g.shape))
    small = cv2.equalizeHist(cv2.resize(g, None, fx=scale, fy=scale) if scale < 1 else g)
    det = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_profileface.xml"))
    best = None
    for flip in (False, True):
        src = cv2.flip(small, 1) if flip else small
        for x, y, w, h in det.detectMultiScale(src, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60)):
            if flip:
                x = src.shape[1] - x - w
            if best is None or w * h > best[2] * best[3]:
                best = (x, y, w, h)
    return None if best is None else tuple(v / scale for v in best)


def prepare(photo_path, out_path, profile_ok=False):
    """profile_ok: auch Halbprofile suchen (Pressefotos realer Personen; Selfies bleiben frontal)."""
    import cv2

    img = ImageOps.exif_transpose(Image.open(photo_path)).convert("RGB")
    face = find_face(img)
    if face is None and profile_ok:
        face = find_profile(img)
    tips, metrics = check_photo(img, face)
    with open(os.path.join(os.path.dirname(out_path), "check.json"), "w") as f:
        json.dump({"tips": tips, "metrics": metrics, "text": check_text(tips)}, f, ensure_ascii=False)
    crop = crop_square(img, face)
    box = None
    if face is not None:  # Gesicht in Koordinaten des (auf 1024 skalierten) Ausschnitts
        x0, y0 = crop.info.get("offset", (0, 0))
        k = 1024 / crop.width
        box = ((face[0] - x0) * k, (face[1] - y0) * k, face[2] * k, face[3] * k)
    crop = crop.resize((1024, 1024), Image.LANCZOS)
    try:
        crop = remove_background(crop)
    except Exception as e:  # noqa: BLE001 - ohne Freistellen geht es trotzdem weiter
        print(f"Hintergrund nicht entfernt: {e}")
    g = cv2.cvtColor(np.asarray(crop), cv2.COLOR_RGB2GRAY)
    g = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(g)
    g = eye_detail(g, box)
    # S-Kurve nur ueber die Person: Haut hell, Augen/Brauen/Haare/Brille kraeftig dunkel
    fg = g < 245
    g = np.where(fg, sa._tone_curve(g, fg, 0.5, 8.0), 255).astype(np.uint8)
    Image.fromarray(g).save(out_path)
    weight = face_weight(1024, box)
    np.save(os.path.splitext(out_path)[0] + "_gewicht.npy", weight)
    np.save(os.path.splitext(out_path)[0] + "_bewertung.npy", weight + EYE_WEIGHT * eye_mask(1024, box))
    return face is not None


def board_png(spec, panel_name, shape, path):
    """Nur die Holzplatte mit Naegeln und Faden, transparenter Hintergrund."""
    panel = sa.make_panel(panel_name, shape)
    s = panel.width
    out = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    out.alpha_composite(panel)
    off_x, off_y = sa.ART_X - sa.MARGIN, sa.ART_Y - sa.MARGIN
    canvas = sa.ThreadCanvas(spec["colors"], spec["alpha"], spec["width"], (22, 20, 20))

    def to_art(i):
        x, y = spec["nails"][i]
        return ((x - sa.ART_X) * sa.SS, (y - sa.ART_Y) * sa.SS)

    canvas.add([(to_art(a), to_art(b), c) for a, b, c in spec["segs"]])
    out.alpha_composite(canvas.layer(), (sa.MARGIN, sa.MARGIN))
    sprite, (scx, scy) = sa.nail_sprite()
    nails = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    for x, y in spec["nails"]:
        nails.alpha_composite(sprite, (int(round(x - off_x - scx)), int(round(y - off_y - scy))))
    nails.putalpha(Image.fromarray(np.minimum(np.asarray(nails.getchannel("A")),
                                              np.asarray(panel.getchannel("A")))))
    out.alpha_composite(nails)
    out.save(path)


def table_jpg(final_jpg, path):
    img = Image.open(final_jpg)
    s = sa.ART + 2 * sa.MARGIN + 60
    x0, y0 = sa.ART_X + sa.ART // 2 - s // 2, sa.ART_Y + sa.ART // 2 - s // 2
    img.crop((x0, y0, x0 + s, y0 + s)).resize((2048, 2048), Image.LANCZOS).save(path, quality=95)


def make(photo, out, shape="circle", panel="panel_white", name="fadenbild"):
    os.makedirs(out, exist_ok=True)
    template = os.path.join(out, "vorlage.png")
    face_found = prepare(photo, template)
    weight = np.load(os.path.splitext(template)[0] + "_gewicht.npy")
    score = np.load(os.path.splitext(template)[0] + "_bewertung.npy")
    spec = sa.style_portrait(template, shape=shape, center=(0.5, 0.5), scale=1.0, preset="selfie",
                             bg_penalty=0.08, weight=weight, score_weight=score)
    video = sa.render(spec, "dark_walnut", panel, shape, out, name)
    table_jpg(os.path.join(out, f"{name}.jpg"), os.path.join(out, f"{name}_tisch.jpg"))
    board_png(spec, panel, shape, os.path.join(out, f"{name}_platte.png"))
    return {"video": video, "tisch": os.path.join(out, f"{name}_tisch.jpg"),
            "platte": os.path.join(out, f"{name}_platte.png"), "face_found": face_found,
            "nails": len(spec["nails"]), "threads": len(spec["segs"])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--photo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--options", default="", help="z.B. 'kreis weiss' oder 'quadrat natur'")
    ap.add_argument("--name", default="fadenbild")
    ap.add_argument("--check-only", action="store_true", help="nur Foto-Check ausgeben")
    args = ap.parse_args()
    if args.check_only:
        os.makedirs(args.out, exist_ok=True)
        img = ImageOps.exif_transpose(Image.open(args.photo)).convert("RGB")
        tips, metrics = check_photo(img)
        with open(os.path.join(args.out, "check.json"), "w") as f:
            json.dump({"tips": tips, "metrics": metrics, "text": check_text(tips)}, f, ensure_ascii=False)
        print(check_text(tips), metrics)
        return
    shape, panel = parse_options(args.options)
    res = make(args.photo, args.out, shape, panel, args.name)
    with open(os.path.join(args.out, "ergebnis.json"), "w") as f:
        json.dump(res, f)
    print({k: v for k, v in res.items() if k in ("face_found", "nails", "threads")})


if __name__ == "__main__":
    main()
