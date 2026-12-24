"""Baut ein Grillbibel-Reel (1080x1920, 30 fps) nach dem Muster "Baut sich selbst":

  0-2 s   Hook: drei Woerter im Takt ueber dem Rezeptfoto, dann die Pointe
  danach  2-4 Zutaten fallen im Takt aufs Brett und werden eingesammelt
  3 s     Garen: Teller auf dem Grill, der Ring laeuft voll, dazu Dauer und Kerntemperatur
  3,5 s   Auflösung: Foto, Rezeptname, Hinweis auf die Bio

  python grillbibel_reel.py --rezept pulled-pork --aus /tmp/test.mp4
  python grillbibel_reel.py --rezept pulled-pork --bilder /tmp/test.jpg   (nur Kontaktbogen)
"""
import argparse
import functools
import math
import os
import re
import subprocess
import tempfile
import zlib

import cv2
import grillbibel_daten as gd
import grillbibel_ton as ton
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
CREME, ORANGE = (255, 240, 214), (255, 122, 66)
BEBAS, MONO = "BebasNeue.ttf", "PlexMono-SemiBold.ttf"
GAR, ENDE = 3.0, 3.5
PLATZ = [(300, 930), (780, 930), (300, 1330), (780, 1330)]
MITTE = (540, 1130)


def weich(x):
    return 1 - (1 - min(1.0, max(0.0, x))) ** 3


@functools.lru_cache(None)
def schrift(name, groesse):
    return ImageFont.truetype(os.path.join(gd.ASSETS, "fonts", name), groesse)


def text(zeilen, max_breite=930):
    """zeilen: [(Text, Schrift, Groesse, Farbe, Abstand danach)], mittig, schrumpft auf die Breite.
    Rueckgabe: vormultipliziertes BGRA."""
    im = Image.new("RGBA", (W, 900), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    y = 60
    for t, f, g, farbe, ab in zeilen:
        while True:
            b = d.textbbox((0, 0), t, font=schrift(f, g))
            if b[2] - b[0] <= max_breite or g <= 24:
                break
            g -= 2
        d.text(((W - (b[2] - b[0])) // 2 - b[0], y - b[1]), t, font=schrift(f, g), fill=farbe + (255,))
        y += b[3] - b[1] + ab
    im = im.crop((0, 0, W, min(900, y + 40)))
    a = im.split()[3].filter(ImageFilter.GaussianBlur(16)).point(lambda v: min(255, int(v * 1.5)))
    schatten = Image.new("RGBA", im.size, (15, 8, 4, 0))
    schatten.putalpha(a)
    a = np.array(Image.alpha_composite(schatten, im))
    al = a[..., 3:].astype(np.float32) / 255
    return np.dstack([a[..., 2::-1] * al, al * 255]).astype(np.uint8)


def drauf(bild, sp, cx, cy, gr=1.0, dreh=0.0, deck=1.0, schatten=0):
    h, w = sp.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), dreh, gr)
    m[0, 2] += cx - w / 2
    m[1, 2] += cy - h / 2
    s = cv2.warpAffine(sp, m, (W, H), flags=cv2.INTER_AREA if gr < .6 else cv2.INTER_LINEAR)
    if schatten:
        q = cv2.resize(s[..., 3], (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        q = np.roll(cv2.GaussianBlur(q, (0, 0), 7), (int(schatten / 4), 0), (0, 1))
        k = 255 - cv2.convertScaleAbs(cv2.resize(q, (W, H)), alpha=.65 * deck)
        bild = cv2.multiply(bild, cv2.merge([k] * 3), scale=1 / 255)
    if deck < 1:
        s = cv2.convertScaleAbs(s, alpha=deck)
    return cv2.add(cv2.multiply(bild, cv2.merge([255 - s[..., 3]] * 3), scale=1 / 255), s[..., :3])


def abdunkeln(img, oben, hoehe):
    g = 1 - oben * np.clip(1 - np.linspace(0, 1, H)[:, None] / hoehe, 0, 1) ** .8
    return np.clip(img * g[..., None], 0, 255).astype(np.uint8)


def lade_bild(quelle):
    if quelle.startswith("http"):
        resp = requests.get(quelle, timeout=60)
        resp.raise_for_status()
        roh = cv2.imdecode(np.frombuffer(resp.content, np.uint8), cv2.IMREAD_COLOR)
    else:
        roh = cv2.imread(quelle)
    if roh is None:
        raise RuntimeError(f"Bild nicht lesbar: {quelle}")
    return roh


def zutat_bild(name):
    pfad = os.path.join(gd.ASSETS, "zutaten", f"{name}.webp")
    if not os.path.exists(pfad):
        return None
    a = np.array(Image.open(pfad).convert("RGBA")).astype(np.float32)
    al = a[..., 3:] / 255
    s = np.dstack([a[..., 2::-1] * al, a[..., 3:]]).astype(np.uint8)
    f = 760 / max(s.shape[:2])
    return cv2.resize(s, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)


class Reel:
    def __init__(self, rezept, foto, texte, ohne_bio=False, nummer=None):
        self.r = rezept
        self.v = rezept["varianten"][0]
        self.nummer = zlib.crc32(rezept["url"].encode()) % 1000 if nummer is None else nummer
        self.rng = np.random.default_rng(self.nummer + 11)
        self.brett = abdunkeln(cv2.imread(os.path.join(gd.ASSETS, "hintergrund", "brett.jpg")), .35, .36)
        self.grill = abdunkeln(cv2.imread(os.path.join(gd.ASSETS, "hintergrund", "grill.jpg")), .30, .40)
        self.kalt = rezept["methoden"] == ["ohne"]
        self.zut = [(b, zutat_bild(b), g, k) for b, g, k in texte["zutaten"]]
        self.schritt = 1.5 if len(self.zut) == 2 else 1.0
        self.t1 = 2.0 + len(self.zut) * self.schritt  # Zutaten fertig
        self.t2 = self.t1 + GAR
        self.dauer = self.t2 + ENDE
        self.roh_foto = foto
        self._buehne(foto)
        self._texte(texte, ohne_bio)
        r = self.rng
        self.funken = [(r.uniform(0, W), r.uniform(0, H), r.uniform(250, 620), r.uniform(0, 6), r.uniform(1.6, 4))
                       for _ in range(46)]
        q = cv2.resize(r.random((40, 12)).astype(np.float32), (270, 960), interpolation=cv2.INTER_CUBIC)
        q = np.clip((cv2.GaussianBlur(q, (0, 0), 9) - .5) * 2.4, 0, 1)
        self.rauch = np.concatenate([q, q[::-1]], 0)

    def _buehne(self, foto):
        """Foto unten formatfuellend, oben weich in Dunkel auslaufend (Platz fuer die Schrift)."""
        oben = 430
        h, w = foto.shape[:2]
        s = max(W / w, (H - oben) / h) * 1.04
        gross = cv2.resize(foto, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
        x = (gross.shape[1] - W) // 2
        y = (gross.shape[0] - (H - oben)) // 2
        teil = gross[y:y + H - oben, x:x + W]
        kopf = cv2.GaussianBlur(cv2.flip(teil[:oben], 0), (0, 0), 14)
        b = np.vstack([kopf, teil])
        n = 90  # Naht verwischen
        naht = cv2.GaussianBlur(b[oben - n:oben + n], (0, 0), 14)
        a = np.clip(1 - np.abs(np.linspace(-1, 1, 2 * n)) * 1.0, 0, 1)[:, None, None]
        b[oben - n:oben + n] = (b[oben - n:oben + n] * (1 - a) + naht * a).astype(np.uint8)
        self.foto = b
        self.foto_dunkel = abdunkeln(b, .90, .44)
        # Teller fuer die Garszene
        k = min(h, w)
        q = cv2.resize(foto[(h - k) // 2:(h + k) // 2, (w - k) // 2:(w + k) // 2], (760, 760),
                       interpolation=cv2.INTER_AREA)
        yy, xx = np.mgrid[0:920, 0:920].astype(np.float32) - 459.5
        rr = np.hypot(xx, yy)
        platte = np.zeros((920, 920, 4), np.float32)
        winkel = np.arctan2(yy, xx)
        glanz = .5 + .5 * np.cos(winkel + 2.2)
        rand = (1 - np.clip((rr - 415) / 2.5, 0, 1))[..., None]
        eisen = np.dstack([34 + 40 * glanz, 36 + 42 * glanz, 40 + 46 * glanz])
        if self.kalt:
            eisen = np.dstack([188 + 34 * glanz, 214 + 26 * glanz, 226 + 22 * glanz])
        eisen *= (1 - .55 * np.exp(-((rr - 384) / 9) ** 2))[..., None]
        platte[..., :3] = eisen * rand
        platte[..., 3:] = rand * 255
        innen = np.zeros((920, 920, 3), np.float32)
        innen[80:840, 80:840] = q
        self.innen = innen
        self.maske = (1 - np.clip((rr - 376) / 3, 0, 1))[..., None]
        self.vignette = np.clip(1.06 - .5 * (rr / 376) ** 5, .3, 1.06)[..., None]
        self.platte = platte

    def teller(self, gar):
        roh = self.innen
        grau = roh.mean(2, keepdims=True)
        blass = (roh * .35 + grau * .65) * np.array([.86, .84, .92], np.float32) * .62
        farbe = np.clip((roh * gar + blass * (1 - gar)) * self.vignette, 0, 255)
        p = self.platte.copy()
        p[..., :3] = p[..., :3] * (1 - self.maske) + farbe * self.maske
        return p.astype(np.uint8)

    def _texte(self, texte, ohne_bio):
        r, v = self.r, self.v
        self.hook = [text([(w.upper(), BEBAS, 300, CREME, 0)]) for w in texte["hook"][:3]]
        self.hook.append(text([(texte["pointe"].upper(), BEBAS, 250, ORANGE, 0)]))
        self.zut_text = [text([(g.upper(), BEBAS, 190, CREME, 34), (k, MONO, 52, ORANGE, 0)] if k else
                              [(g.upper(), BEBAS, 190, CREME, 0)]) for _, _, g, k in self.zut]
        kopf = " · ".join(gd.METHODEN.get(m, m) for m in r["methoden"])
        dauer = v["werte"].get("Gesamtdauer", r["dauer"])
        if len(r["varianten"]) > 1:
            dauer = r["dauer"]  # Spanne ueber alle Methoden
        dauer = re.sub(r"\s*\(.*?\)", "", dauer).replace("~", "ca. ")
        self.gar_text = text([(dauer.upper(), BEBAS, 200, CREME, 34), (kopf, MONO, 50, ORANGE, 0)])
        kern = v["werte"].get("Kerntemperatur", "")
        self.kern = [int(x) for x in re.findall(r"\d+", kern)]
        self.kern_text = kern
        probe = v["werte"].get("Garprobe", "")
        self.unten = None if self.kern else (probe or ("Ohne Grill" if self.kalt else ""))
        if self.kalt and not probe:
            self.unten = v["werte"].get("Ergibt") or (
                f"für {v['werte']['Personen']} Personen" if v["werte"].get("Personen") else "")
        self.unten_bild = text([(self.unten.upper(), BEBAS, 96, CREME, 0)], 820) if self.unten else None
        name, zeilen = r["name"], []
        if len(name) > 17 and re.search(r"[ -]", name):
            stellen = [m.end() for m in re.finditer(r"[ -]", name)]
            i = min(stellen, key=lambda s: abs(s - len(name) / 2))
            zeilen = [name[:i].strip(), name[i:].strip()]
        titel = [(z.upper(), BEBAS, 150, CREME, 20) for z in zeilen] or [(name.upper(), BEBAS, 210, CREME, 30)]
        titel[-1] = titel[-1][:4] + (32,)
        titel.append(("Grillbibel", MONO, 48, CREME, 28))
        if r.get("credit"):
            titel.append((f"Rezept von {r['credit']}", MONO, 46, ORANGE, 28))
        if not ohne_bio:
            titel.append(("Ganzes Rezept: Link in der Bio", MONO, 46, ORANGE, 0))
        self.titel = text(titel)

    # ---------- Effekte ----------
    def dampf(self, fr, t, staerke):
        o = int(t * 95) % 960
        s = np.take(self.rauch, range(o, o + 480), 0, mode="wrap")
        s = s * np.clip(1.15 - np.linspace(0, 1, 480)[:, None], 0, 1) * np.linspace(1, .15, 480)[:, None]
        m = np.clip(cv2.resize(s, (W, H)) * staerke * 66, 0, 255).astype(np.uint8)
        return cv2.add(fr, cv2.merge([cv2.convertScaleAbs(m, alpha=.85), cv2.convertScaleAbs(m, alpha=.92), m]))

    def glut(self, fr, t, staerke):
        lay = np.zeros((H // 2, W // 2, 3), np.uint8)
        for x, y, v, ph, r in self.funken:
            yy, xx = (y - v * t) % H, x + 34 * math.sin(t * 3 + ph)
            b = staerke * (.5 + .5 * math.sin(t * 9 + ph * 3)) * (yy / H) ** .5
            cv2.circle(lay, (int(xx * 8), int(yy * 8)), int(r * 8), (int(50 * b), int(150 * b), int(255 * b)),
                       -1, cv2.LINE_AA, 4)
        lay = cv2.add(lay, cv2.GaussianBlur(lay, (0, 0), 5))
        return cv2.add(fr, cv2.resize(lay, (W, H)))

    def schild(self, fr, sp, t, t0, t1, y=400):
        if not t0 <= t < t1:
            return fr
        p = weich((t - t0) / .16) if t0 > 0 else 1
        return drauf(fr, sp, W / 2, y, 1.18 - .18 * p, 0, min(1, .35 + p) if t1 - t > .08 else .6)

    @staticmethod
    def ruck(fr, t, schlaege):
        dx = dy = 0
        for h, a in schlaege:
            q = t - h
            if 0 <= q < .3:
                dy += a * math.exp(-q * 14) * math.cos(q * 70)
                dx += a * .4 * math.exp(-q * 14) * math.sin(q * 55)
        if abs(dx) + abs(dy) < .3:
            return fr
        m = np.float32([[1.02, 0, dx - W * .01], [0, 1.02, dy - H * .01]])
        return cv2.warpAffine(fr, m, (W, H), borderMode=cv2.BORDER_REPLICATE)

    def foto_bild(self, zoom):
        m = np.float32([[zoom, 0, W / 2 * (1 - zoom)], [0, zoom, 1180 * (1 - zoom)]])
        return cv2.warpAffine(self.foto_dunkel, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    # ---------- Szenen ----------
    def bild(self, t):
        if t < 2:
            fr = self.dampf(self.foto_bild(1 + .06 * t / 2), t + 3, 0 if self.kalt else .7)
            if not self.kalt:
                fr = self.glut(fr, t, .7)
            for i, sp in enumerate(self.hook):
                fr = self.schild(fr, sp, t, i * .5, (i + 1) * .5, 390)
            return self.ruck(fr, t, [(.5, 10), (1, 10), (1.5, 16)])
        if t < self.t1:
            return self.zutaten(t)
        if t < self.t2:
            return self.garen(t)
        q = t - self.t2
        fr = self.dampf(self.foto_bild(1 + .16 * (1 - weich(q / .6))), t, 0 if self.kalt else .7)
        if not self.kalt:
            fr = self.glut(fr, t - self.dauer, .7)
        fr = self.schild(fr, self.titel, t, self.t2 + .25, self.dauer - .01, 400)
        if q < .14:
            fr = cv2.addWeighted(fr, 1, np.full_like(fr, (200, 235, 255)), .8 * (1 - q / .14), 0)
        return self.ruck(fr, t, [(self.t2, 20)])

    def zutaten(self, t):
        fr = self.brett.copy()
        n = len(self.zut)
        platz = PLATZ if n > 2 else [(300, 1130), (780, 1130)]
        if n == 3:
            platz = [(300, 930), (780, 930), (540, 1330)]
        sammeln = weich((t - (self.t1 - .30)) / .30)
        schlaege = []
        for i, (_, sp, _, _) in enumerate(self.zut):
            land = 2 + i * self.schritt + .25
            schlaege.append((land, 22))
            if sp is None or t < land - .23:
                continue
            weg = weich((t - (land + self.schritt - .25)) / .28) if i < n - 1 else 0
            if t < land:
                p = (t - (land - .23)) / .23
                fr = drauf(fr, sp, *(MITTE[0], -500 + (MITTE[1] + 500) * p * p), 1.15, (1 - p) * (14 if i % 2 else -14),
                           1, 40)
                continue
            q = t - land
            gr = 1 + .10 * math.exp(-q * 12) * math.cos(q * 32)
            x = MITTE[0] + (platz[i][0] - MITTE[0]) * weg
            y = MITTE[1] + (platz[i][1] - MITTE[1]) * weg
            gr = gr * (1 - weg) + .50 * weg
            if sammeln > 0:
                x, y = x + (MITTE[0] - x) * sammeln, y + (MITTE[1] - y) * sammeln
                gr *= 1 - .92 * sammeln
            fr = drauf(fr, sp, x, y, gr, 0, 1, 20)
        for i, sp in enumerate(self.zut_text):
            fr = self.schild(fr, sp, t, 2 + i * self.schritt + (.2 if i == 0 else 0), 2 + (i + 1) * self.schritt)
        return self.ruck(fr, t, schlaege)

    def garen(self, t):
        q = t - self.t1
        p = min(1.0, max(0.0, (q - .25) / 2.1))
        p = p * p * (3 - 2 * p)
        fr = (self.brett if self.kalt else self.grill).copy()
        rein = weich(q / .25)
        gr = (.55 + .45 * rein) * (1 + .02 * q)
        fr = drauf(fr, self.teller(p), 540, 1130, gr * .93, 0, 1, 26)
        # Fortschrittsring
        rad, dick = int(420 * gr * .93), 16
        ueber = np.zeros((H, W), np.uint8)
        cv2.ellipse(ueber, (540, 1130), (rad, rad), -90, 0, 360 * p, 255, dick, cv2.LINE_AA)
        m = cv2.merge([ueber] * 3)
        fr = cv2.add(cv2.multiply(fr, 255 - m, scale=1 / 255),
                     cv2.multiply(m, np.full_like(m, (66, 122, 255)), scale=1 / 255))
        if not self.kalt:
            fr = self.glut(self.dampf(fr, t, .7), t, 1)
        fr = self.schild(fr, self.gar_text, t, self.t1, self.t2)
        if self.kern:
            ziel = self.kern[0]
            wert = f"{int(round(7 + (ziel - 7) * p))} °C" if p < 1 else self.kern_text.upper()
            fr = drauf(fr, text([(wert + " IM KERN", BEBAS, 100, CREME, 0)], 820), W / 2, 1610 - 20)
        elif self.unten_bild is not None and q > .5:
            fr = drauf(fr, self.unten_bild, W / 2, 1590, 1, 0, weich((q - .5) / .2))
        if q < .1:
            fr = cv2.addWeighted(fr, 1, np.full_like(fr, (40, 110, 255)), .5 * (1 - q / .1), 0)
        return fr

    def ton_datei(self, pfad):
        lands = [2 + i * self.schritt + .25 for i in range(len(self.zut))]
        schlaege = [(.5, .5), (1, .5), (1.5, .7)] + [(x, .9) for x in lands] + [(self.t2, 1.1)]
        wuschen = [(x - .3, .3, .35) for x in lands] + [(self.t1 - .3, .3, .4), (self.t2 - .8, .8, .5)]
        ton.erzeuge(pfad, self.dauer, schlaege, wuschen, self.t1, self.t2, self.nummer, not self.kalt)

    def rendern(self, aus):
        with tempfile.TemporaryDirectory() as tmp:
            klang = ton.eigene_musik(os.path.join(gd.ASSETS, "musik"), self.nummer)
            if not klang:
                klang = os.path.join(tmp, "ton.wav")
                self.ton_datei(klang)
            n = int(round(self.dauer * FPS))
            cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                   "-r", str(FPS), "-i", "-", "-i", klang, "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
                   "-crf", "19", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                   "-t", f"{self.dauer:.3f}", "-af", f"afade=t=out:st={self.dauer - .4:.2f}:d=0.4",
                   "-movflags", "+faststart", aus]
            p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
            for i in range(n):
                p.stdin.write(self.bild(i / FPS).tobytes())
            p.stdin.close()
            if p.wait() != 0:
                raise RuntimeError("ffmpeg fehlgeschlagen")
        return aus


def baue(rezept, foto_quelle=None, **kw):
    foto = lade_bild(foto_quelle or gd.SEITE + rezept["bild"])
    return Reel(rezept, foto, gd.texte_fuer(rezept), **kw)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rezept", required=True)
    parser.add_argument("--aus")
    parser.add_argument("--bilder")
    parser.add_argument("--rezepte", help="lokale rezepte.json statt Website")
    parser.add_argument("--fotos", help="lokaler Ordner mit Rezeptfotos")
    args = parser.parse_args()
    r = next(x for x in gd.lade_rezepte(args.rezepte) if x["url"] == args.rezept)
    reel = baue(r, os.path.join(args.fotos, r["bild"]) if args.fotos else None)
    if args.bilder:
        ts = [.1, 1.7] + [2 + (i + .6) * reel.schritt for i in range(len(reel.zut))] + \
             [reel.t1 + .5, reel.t2 - .3, reel.dauer - 1]
        cv2.imwrite(args.bilder, np.hstack([cv2.resize(reel.bild(t), (324, 576), interpolation=cv2.INTER_AREA)
                                            for t in ts]))
    if args.aus:
        reel.rendern(args.aus)
        print(args.aus, f"{reel.dauer:.1f} s")


if __name__ == "__main__":
    main()
