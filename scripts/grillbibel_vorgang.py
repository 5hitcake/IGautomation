"""Animierte Arbeitsschritte fuer die Grillbibel-Reels (Puerieren, Ruehren, Schneiden, Spiesse stecken ...).

Jede Szene ist eine Funktion mit Zustand: Klasse(kueche, zutaten, **optionen) und bild(q, d) -> Bild zur Zeit q von d.
Ein Eintrag in content/grillbibel/reels.json: "vorgang": [["puerieren", "Pürieren", ["mango", "mayo"], {...}], ...]
Fehlt er (neue Rezepte), waehlt automatisch() passende Szenen nach den Ueberschriften der Schritte.
"""
import math
import re

import cv2
import numpy as np

W, H = 1080, 1920
CX, CY = 540, 1130
FLEISCH = {"schweinenacken", "brisket", "ribeye", "rindfleisch", "nackensteak", "ribs", "bacon", "hack", "haehnchen",
           "haehnchenkeulen", "wings", "putenbrust", "lammkarree", "lammkeule", "bratwurst", "fleischwurst"}
PULVER = {"rub", "salz_pfeffer", "maismehl"}
# Bild, aus dem gegarte Stuecke geschnitten werden (sonst <name>_gar oder umgefaerbt)
GAR_TEXTUR = {"schweinenacken": "wuerfel_gar", "hack": "patty_gar", "rindfleisch": "wuerfel_gar"}
# Fluessiges und Cremiges: Farbe (RGB) statt Bildausschnitt
FARBEN = {"mayo": (247, 236, 200), "joghurt": (248, 246, 240), "frischkaese": (248, 245, 236), "ketchup": (178, 28, 18),
          "tomatensauce": (165, 38, 22), "bbqsauce": (98, 26, 14), "ajvar": (188, 58, 24), "senf": (214, 160, 40),
          "honig": (226, 150, 30), "ahornsirup": (150, 72, 18), "oel": (214, 188, 60), "saft": (232, 184, 96),
          "bourbon": (176, 96, 30), "bier": (70, 34, 16), "teig": (244, 224, 176), "ei": (240, 178, 50),
          "butter": (248, 216, 112), "melasse": (46, 22, 14), "balsamico": (52, 26, 18), "essig": (206, 160, 84), "tomatenmark": (150, 26, 14), "zitrone": (250, 226, 90), "limette": (190, 210, 90), "orange": (246, 160, 40)}


def weich(x):
    return 1 - (1 - min(1.0, max(0.0, x))) ** 3


def sanft(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def bgr(rgb):
    return np.array(rgb[::-1], np.float32)


def kleb(bild, sp, cx, cy, gr=1.0, dreh=0.0, gx=1.0, gy=1.0, schatten=0, deck=1.0):
    """Setzt ein vormultipliziertes BGRA-Bild auf (nur der betroffene Ausschnitt wird gerechnet). Aendert bild."""
    h, w = sp.shape[:2]
    c, s = math.cos(math.radians(dreh)), math.sin(math.radians(dreh))
    a = np.array([[gr * gx * c, gr * gy * s], [-gr * gx * s, gr * gy * c]])
    ew, eh = abs(a[0, 0]) * w + abs(a[0, 1]) * h, abs(a[1, 0]) * w + abs(a[1, 1]) * h
    rand = 3 * schatten + 2
    x0, y0 = int(max(0, cx - ew / 2 - rand)), int(max(0, cy - eh / 2 - rand))
    x1, y1 = int(min(W, cx + ew / 2 + rand)), int(min(H, cy + eh / 2 + rand))
    if x1 - x0 < 2 or y1 - y0 < 2 or deck <= 0:
        return bild
    m = np.float32([[a[0, 0], a[0, 1], cx - x0 - a[0, 0] * w / 2 - a[0, 1] * h / 2],
                    [a[1, 0], a[1, 1], cy - y0 - a[1, 0] * w / 2 - a[1, 1] * h / 2]])
    t = cv2.warpAffine(sp, m, (x1 - x0, y1 - y0), flags=cv2.INTER_AREA if gr < .6 else cv2.INTER_LINEAR)
    teil = bild[y0:y1, x0:x1]
    if schatten:
        k = max(1, schatten // 4)
        q = cv2.resize(t[..., 3], None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)
        q = cv2.GaussianBlur(np.roll(q, (k, 0), (0, 1)), (0, 0), k * .8 + .5)
        q = 255 - cv2.convertScaleAbs(cv2.resize(q, (t.shape[1], t.shape[0])), alpha=.6 * deck)
        teil = cv2.multiply(teil, cv2.merge([q] * 3), scale=1 / 255)
    if deck < 1:
        t = cv2.convertScaleAbs(t, alpha=deck)
    bild[y0:y1, x0:x1] = cv2.add(cv2.multiply(teil, cv2.merge([255 - t[..., 3]] * 3), scale=1 / 255), t[..., :3])
    return bild


def lege(unten, sp, cx, cy, dreh):
    """Setzt sp auf ein anderes freigestelltes Bild (beide vormultipliziertes BGRA)."""
    h, w = sp.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), dreh, 1)
    m[:, 2] += (cx - w / 2, cy - h / 2)
    t = cv2.warpAffine(sp, m, (unten.shape[1], unten.shape[0]))
    return cv2.add(cv2.multiply(unten, cv2.merge([255 - t[..., 3]] * 4), scale=1 / 255), t)


def rauschen(rng, h, w, fein):
    r = rng.random((max(2, h // fein + 2), max(2, w // fein + 2))).astype(np.float32)
    return cv2.resize(r, (w, h), interpolation=cv2.INTER_CUBIC)


def gebraten(sp, rng, fleisch=True, streifen=True, glasur=0.0):
    """Gegarte Fassung einer Zutat: Fleisch wird braun, Gemuese bekommt Roeststellen; dazu Grillstreifen."""
    h, w = sp.shape[:2]
    al = sp[..., 3:].astype(np.float32) / 255
    farbe = sp[..., :3].astype(np.float32)
    n = rauschen(rng, h, w, 60)[..., None] * .6 + rauschen(rng, h, w, 14)[..., None] * .4
    if fleisch:
        g = farbe.mean(2, keepdims=True) / np.maximum(al * 255, 1)
        g = np.clip((g - .15) / .75, 0, 1) ** .9
        aus = (np.array([8, 16, 40], np.float32) * (1 - g) + np.array([44, 88, 160], np.float32) * g)
        aus = aus * (.45 + 1.0 * n) * al
    else:
        aus = farbe * np.array([.72, .86, .97], np.float32)
        fleck = np.clip((n - .5) * 3, 0, 1) * .7
        aus = aus * (1 - fleck) + np.array([44, 98, 168], np.float32) * al * fleck
    if glasur:
        aus = aus * (1 - glasur) + aus * np.array([.5, .62, 1.12], np.float32) * glasur
    if streifen:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        s = np.clip(np.cos((xx + yy * .55) * 2 * math.pi / (w / 5.2)) * 5 - 3.6, 0, 1)[..., None]
        aus = aus * (1 - .72 * s) + np.array([10, 16, 24], np.float32) * al * .72 * s
    return np.dstack([np.clip(aus, 0, 255), al * 255]).astype(np.uint8)


def mische(a, b, x):
    return cv2.addWeighted(a, 1 - x, b, x, 0)


class Kueche:
    """Bilder und Effekte, die alle Szenen teilen."""

    def __init__(self, reel, lade):
        self.reel, self.lade = reel, lade
        self.rng = np.random.default_rng(reel.nummer + 77)
        self.brett = reel.brett
        self.stand = {}  # Zutaten, die ein frueherer Schritt veraendert hat (gewuerzt, bestrichen, belegt)
        self.dauer = 2.0  # Laenge der Szene, die gerade gebaut wird
        self.drehung = 0  # wie weit der Inhalt der Pfanne schon herumgeruehrt wurde
        self.pfannen_teile = None  # Stuecke der letzten Pfannenszene, damit sie im naechsten Schritt genau so liegen
        self.topf_lagen = []  # Inhalt des Dutch Ovens aus dem vorigen Schritt
        self.ungewuerzt = {}  # Bild vor dem Wuerzen (dreht sich etwas, liegen die Kruemel einzeln darauf)
        self.krumen = {}  # Gewuerzfarben je Zutat fuer geschnittene Stuecke
        self.grill = reel.brett if reel.kalt else reel.grill  # ohne Grill: Topf und Pfanne stehen auf dem Holz
        k = cv2.resize(reel.roh_foto, (90, 90), interpolation=cv2.INTER_AREA)[32:58, 32:58].reshape(-1, 3)
        self.foto_farbe = tuple(int(x) for x in np.median(k, 0)[::-1])

    def bild(self, name):
        return self.lade(name)

    def farbe(self, name):
        if name in FARBEN:
            return bgr(FARBEN[name])
        sp = self.bild(name)
        if sp is None:
            return bgr((200, 160, 110))
        m = sp[..., 3] > 250
        return np.median(sp[m][:, :3].astype(np.float32), 0)

    def gegart(self, name, groesse, streifen=True):
        """Gegarte Fassung in gleicher Groesse: eigenes Bild <name>_gar, sonst umgefaerbt."""
        if name + "_gar" in self.stand:
            return self.geraet(name + "_gar", groesse)
        if self.bild(name + "_gar") is not None:
            return self.geraet(name + "_gar", groesse)
        return gebraten(self.geraet(name, groesse), self.rng, name in FLEISCH, streifen)

    def textur(self, name, n, maske, gar=False):
        """Ausschnitt n x n aus dem Bild der Zutat (Fluessiges und Pulver: Farbe)."""
        r, sp = self.rng, self.bild(name)
        if name in FARBEN or name in PULVER or sp is None:
            return np.ones((n, n, 3), np.float32) * self.farbe(name)
        if gar:
            fertig = self.bild(GAR_TEXTUR.get(name, name + "_gar"))
            sp = fertig if fertig is not None else gebraten(sp, r, name in FLEISCH, False)
        fest = cv2.erode((sp[..., 3] > 250).astype(np.uint8), np.ones((9, 9), np.uint8))
        ys, xs = np.nonzero(fest)
        bestes = (0, None)
        for _ in range(24):
            i = r.integers(len(ys))
            yy, xx = ys[i] - n // 2, xs[i] - n // 2
            if yy < 0 or xx < 0 or yy + n > sp.shape[0] or xx + n > sp.shape[1]:
                continue
            t = sp[yy:yy + n, xx:xx + n]
            voll = (t[..., 3] > 250)[maske > 128].mean()
            if voll > bestes[0]:
                bestes = (voll, t)
            if voll > .97:
                break
        grund = np.ones((n, n, 3), np.float32) * np.median(sp[fest > 0][:, :3].astype(np.float32), 0)
        if bestes[1] is None:
            return grund
        t = bestes[1].astype(np.float32)
        return t[..., :3] + grund * (1 - t[..., 3:] / 255)

    def stueck(self, name, gr, laenge=1.0):
        paar = self._stueck(name, gr, laenge)
        if name in self.krumen:  # Gewuerz bleibt auch auf den Stuecken
            sp, farben, r = paar[0].copy(), self.krumen[name], self.rng
            h, w = sp.shape[:2]
            for x, y, f in zip(r.uniform(0, w, 60), r.uniform(0, h, 60), farben[r.integers(0, len(farben), 60)]):
                if sp[int(y), int(x), 3] > 220:
                    cv2.circle(sp, (int(x * 8), int(y * 8)), int(r.uniform(12, 30)), (*(int(c) for c in f), 255), -1, cv2.LINE_AA, 3)
            paar[0] = sp
        return paar

    def _stueck(self, name, gr, laenge):
        """Geschnittenes Stueck, roh und gegart: unregelmaessiges Vieleck aus dem Bild der Zutat, mit Licht."""
        r = self.rng
        if self.bild("s_" + name) is not None:  # eigenes Bild eines einzelnen Stuecks
            n = int(gr * 1.25) + 2
            eins = self.geraet("s_" + name, n)
            gar = "s_" + name + "_gar"
            gar = self.geraet(gar, n) if self.bild(gar) is not None else gebraten(eins, r, name in FLEISCH, False)
            aus = []
            for sp in (eins, gar):
                oben, links = (n + 2 - sp.shape[0]) // 2, (n + 2 - sp.shape[1]) // 2
                aus.append(cv2.copyMakeBorder(sp, oben, n + 2 - sp.shape[0] - oben, links, n + 2 - sp.shape[1] - links,
                                              cv2.BORDER_CONSTANT))
            return aus
        n = int(gr * 1.5 * max(1, laenge)) + 6
        x, y = np.meshgrid(np.arange(n) - n / 2, np.arange(n) - n / 2)
        ecken = np.sort(r.uniform(0, 2 * np.pi, 7) * .35 + np.linspace(0, 2 * np.pi, 7, endpoint=False))
        rad = gr / 2 * r.uniform(.86, 1.14, 7)
        pts = np.stack([np.cos(ecken) * rad * laenge, np.sin(ecken) * rad], 1) + n / 2
        maske = np.zeros((n, n), np.uint8)
        cv2.fillPoly(maske, [np.int32(pts * 16)], 255, cv2.LINE_AA, 4)
        maske = cv2.GaussianBlur(maske, (0, 0), max(.8, gr / 26))
        maske = np.clip((maske.astype(np.float32) - 90) * 2.4, 0, 255)
        tief = np.clip(cv2.distanceTransform((maske > 128).astype(np.uint8), cv2.DIST_L2, 3) / (gr * .16), 0, 1)
        licht = .72 + .28 * tief + .16 * (1 - tief) * np.clip(-(x + y) / (gr * .7), -1, 1)
        al = maske[..., None] / 255
        return [np.dstack([np.clip(self.textur(name, n, maske, g) * licht[..., None], 0, 255) * al, maske]).astype(np.uint8)
                for g in (False, True)]

    def streuung(self, namen, n, radius, gr, laenge=1.0):
        """n Stuecke, gleichmaessig in einem Kreis verteilt: [(Bild, x, y, Drehung, Zutat, Bild gegart)]"""
        aus = []
        for i in range(n):
            name = namen[i % len(namen)]
            w = i * 2.39996 + self.rng.uniform(-.3, .3)
            a = radius * math.sqrt((i + .5) / n)
            sp, gar = self.stueck(name, gr * self.rng.uniform(.85, 1.15), laenge)
            aus.append([sp, a * math.cos(w), a * math.sin(w), self.rng.uniform(0, 360), i % len(namen), gar])
        self.rng.shuffle(aus)
        return aus

    def geraet(self, name, groesse):
        sp = self.stand.get(name)
        if sp is None:
            sp = self.bild(name)
        f = groesse / max(sp.shape[:2])
        return cv2.resize(sp, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)

    def feuer(self, fr, t, dampf=.8, glut=1.0):
        fr = self.reel.dampf(fr, t, dampf)
        return fr if self.reel.kalt else self.reel.glut(fr, t, glut)


def kreisel(tex, winkel, dreh):
    """Dreht die Mitte staerker als den Rand (Strudel). tex: quadratisch."""
    n = tex.shape[0]
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) - n / 2
    r = np.sqrt(x * x + y * y) / (n / 2)
    a = np.arctan2(y, x) + winkel * np.exp(-r * 1.7) + dreh
    q = r * n / 2
    return cv2.remap(tex, (q * np.cos(a) + n / 2).astype(np.float32), (q * np.sin(a) + n / 2).astype(np.float32),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def runde_maske(n, r, weichheit=5):
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) - n / 2
    return np.clip((r - np.hypot(x, y)) / weichheit + .5, 0, 1)


class Puerieren:
    """Standmixer von vorn: Stuecke fallen hinein, wirbeln und werden zu einer glatten Creme."""

    def __init__(self, k, zutaten, farbe=None):
        self.k = k
        self.mixer = k.geraet("g_mixer", 1010)
        h, w = self.mixer.shape[:2]
        self.w, self.h = w, h
        # Glas: oben/unten, links/rechts als Anteil des Bildes
        self.oben, self.unten = .16 * h, .50 * h
        ecken = np.array([[.108, .160], [.705, .160], [.664, .522], [.182, .522]]) * [w, h]
        m = np.zeros((h, w), np.uint8)
        cv2.fillPoly(m, [np.int32(ecken * 16)], 255, cv2.LINE_AA, 4)
        self.maske = cv2.GaussianBlur(m, (0, 0), 2).astype(np.float32)[..., None] / 255
        self.mitte = .415 * w
        self.halb = .24 * w
        self.farbe = bgr(farbe or k.foto_farbe)
        fest = [z for z in zutaten if z not in PULVER] or zutaten
        self.teile = []
        for i in range(20):
            sp = k.stueck(fest[i % len(fest)], k.rng.uniform(66, 96))[0]
            self.teile.append((sp, k.rng.uniform(0, 6.28), k.rng.uniform(.25, .95), k.rng.uniform(5, 10), i))
        self.streif = np.concatenate([rauschen(k.rng, 300, w * 3, 26)] * 2, 0)
        self.bunt = [k.farbe(z) for z in fest]

    def bild(self, q, d):
        k = self.k
        fr = k.brett.copy()
        start = .5
        lauf = max(0, q - start)
        glatt = sanft(lauf / max(.1, d - start - .25))
        h, w = self.h, self.w
        inhalt = np.zeros((H, W, 4), np.uint8)[:h, :w].copy()
        if glatt > 0:
            # Creme mit Schlieren in den Farben der Zutaten, die nach und nach verschwinden
            o = int(lauf * 1900) % (w * 2)
            s = np.roll(self.streif[:h if h <= 600 else 600], -o, 1)[:, :w]
            s = cv2.resize(s, (w, h))
            s = cv2.GaussianBlur(s, (0, 0), sigmaX=26, sigmaY=3)
            s = np.clip((s - .3) * 2.2, 0, .999)
            pal = np.array(self.bunt, np.float32)
            f = pal[(s * len(pal)).astype(np.int32)]
            f = cv2.GaussianBlur(f, (0, 0), 6)
            m = glatt ** .8
            f = f * (1 - m) + (self.farbe * (.90 + .20 * s[..., None])) * m
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            trichter = 60 * min(1, lauf * 3) * np.exp(-((xx - self.mitte) / 60) ** 2)
            welle = 7 * np.sin(xx / 19 + lauf * 34) + 5 * np.sin(xx / 11 - lauf * 45)
            pegel = self.oben + .045 * h + trichter + welle * min(1, lauf * 4)
            a = np.clip((yy - pegel) / 3 + .5, 0, 1) * min(1, lauf / .35)
            f *= (.86 + .14 * np.clip(1 - np.abs(xx - self.mitte) / (self.halb * 1.5), 0, 1))[..., None]
            f = np.where((np.abs(yy - pegel) < 5)[..., None], np.minimum(255, f * 1.14), f)
            inhalt = np.dstack([np.clip(f, 0, 255) * a[..., None], a * 255]).astype(np.uint8)
        # Stuecke
        flaeche = np.zeros((H, W, 3), np.uint8)
        flaeche[:h, :w] = 255
        if glatt > 0:
            flaeche[:h, :w] = cv2.add(cv2.multiply(flaeche[:h, :w], cv2.merge([255 - inhalt[..., 3]] * 3), scale=1 / 255),
                                      inhalt[..., :3])
        for sp, ph, tief, tempo, i in self.teile:
            zeile, platz = divmod(i, 4)
            zx = self.mitte + (platz - 1.5) * 74 + (zeile % 2) * 22 - 11
            zy = self.unten - 26 - zeile * 58
            x, y = zx, zy
            if lauf > 0:
                m = min(1, lauf / .25)
                wi = ph + lauf * tempo * 2.2
                x = zx * (1 - m) + (self.mitte + self.halb * .86 * math.sin(wi)) * m
                y = zy * (1 - m) + (self.unten - tief * (self.unten - self.oben) + 26 * math.sin(wi * 1.7)) * m
            sichtbar = 1 - sanft((glatt - .12) / .5)
            if sichtbar > .03:
                kleb(flaeche, sp, x, y, (.55 + .45 * sichtbar), ph * 57 + lauf * tempo * 150, deck=min(1, sichtbar * 1.6))
        mix = self.mixer.copy()
        glas = self.mixer[..., :3].astype(np.float32)
        innen = flaeche[:h, :w].astype(np.float32) * np.clip(glas / 232, 0, 1.12)
        innen += np.clip(glas - 244, 0, 11) * 4
        mix[..., :3] = np.clip(glas * (1 - self.maske) + innen * self.maske, 0, 255).astype(np.uint8)
        ruettel = min(1, lauf * 5) * (1 if q < d - .2 else .2)
        x = CX + 26 + 5 * math.sin(q * 95) * ruettel
        y = CY + 3 * math.cos(q * 81) * ruettel
        return kleb(fr, mix, x, y, 1, .5 * math.sin(q * 70) * ruettel, schatten=44)


class Ruehren:
    """Schuessel von oben: Cremiges wird mit Loeffel oder Schneebesen zu einer Farbe verruehrt."""

    def __init__(self, k, zutaten, farbe=None, mit="g_loeffel", stuecke=(), topf=False, pfanne=False, basis=None,
                 drin=(), stuecke_gar=False, nacheinander=False, stueck_gr=52,
                 tropft=None):
        """basis: Farbe aus dem vorigen Schritt, zutaten kommen dann nur noch dazu. drin: Gegartes, das schon drin liegt.
        pfanne: in derselben Pfanne weiter, in der gerade angebraten wurde.
        nacheinander: die Zutaten kommen eine nach der anderen dazu, danach wird verruehrt.
        tropft: Fluessigkeit, die waehrend des Ruehrens troepfchenweise dazukommt."""
        self.tropfen = tuple(int(c) for c in bgr(FARBEN[tropft])) if tropft else None
        self.k = k
        self.topf = topf or pfanne
        self.cy, self.dy = (CY - 70, 0) if pfanne else (CY, 0)
        self.gefaess = k.geraet("g_topf", 1040) if topf else k.geraet("g_schuessel", 900)
        if pfanne:
            self.gefaess = k.geraet("g_pfanne", 1320)
            self.dy = int((.5 - .347) * self.gefaess.shape[0])
        r = self.r = int(.272 * self.gefaess.shape[0]) if pfanne else int((.345 * self.gefaess.shape[1]) if topf else .40 * self.gefaess.shape[1])
        n = self.n = 2 * r + 8
        self.maske = runde_maske(n, r)
        self.ziel = bgr(farbe or k.foto_farbe)
        grund = bgr(basis) if basis else k.farbe(zutaten[0])
        tex = np.ones((n, n, 3), np.float32) * grund
        y, x = np.mgrid[0:n, 0:n].astype(np.float32) - n / 2
        uebrige = zutaten if basis or nacheinander else zutaten[1:] or zutaten[:1]
        self.stufen = [tex] if nacheinander else None
        leer = nacheinander and not basis  # Schuessel ist anfangs leer, nur die Kleckse liegen darin
        self.belegt = [np.zeros((n, n), np.float32)] if leer else None
        for i, z in enumerate(uebrige * (2 if len(uebrige) < 3 and not nacheinander else 1)):
            w = i * 2.4 + 1
            px, py, rad = .46 * r * math.cos(w), .46 * r * math.sin(w), r * (.36 if z not in PULVER else .28)
            if nacheinander:  # die erste Zutat ist die Hauptmenge
                rad, px, py = (r * .80, 0, 0) if i == 0 else (r * .25, px, py)
            m = np.clip((rad - np.hypot(x - px, y - py) + 26 * (rauschen(k.rng, n, n, 60) - .5)) / 7, 0, 1)[..., None]
            tex = tex * (1 - m) + k.farbe(z) * m
            if nacheinander:
                self.stufen.append(tex)
            if leer:
                self.belegt.append(np.maximum(self.belegt[-1], m[..., 0]))
        licht = 1 + .10 * np.clip((rauschen(k.rng, n, n, 46) - .5) * 2, -1, 1)[..., None]
        self.tex = np.clip(tex * licht, 0, 255).astype(np.uint8)
        if nacheinander:
            self.stufen = [np.clip(t * licht, 0, 255).astype(np.uint8) for t in self.stufen]
        self.ab = .3 * (len(uebrige) + 1) if nacheinander else 0  # ab hier wird verruehrt
        rr, a = np.hypot(x, y) / r, np.arctan2(y, x)
        rille = np.sin(a * 2 + rr * 17) * np.clip(1.1 - rr, 0, 1) * np.clip(rr * 5, 0, 1)
        self.fertig = np.clip(self.ziel * (1 + .11 * rille[..., None]) + 10 * np.clip(rille, 0, 1)[..., None], 0, 255
                              ).astype(np.uint8)
        self.rand = np.clip(1.0 - .30 * np.clip((rr - .80) / .2, 0, 1), 0, 1)[..., None]
        self.werkzeug = k.geraet(mit, 900)
        self.neu = bool(basis)  # Stuecke fallen erst hinein
        self.teile = k.streuung(list(stuecke), 22, r * .8, stueck_gr) if stuecke else []
        if stuecke_gar:
            self.teile = [[t[5], *t[1:]] for t in self.teile]
        self.fest_ab = len(self.teile)
        self.start = 0
        if drin and pfanne and k.pfannen_teile:  # genau so weiter, wie es im vorigen Schritt lag
            self.teile += [[t[1], t[2], t[3], t[4], t[5], t[1]] for t in k.pfannen_teile]
            self.start = k.drehung
            c, si = math.cos(-self.start), math.sin(-self.start)
            for t in self.teile[:self.fest_ab]:  # Neues liegt auch im naechsten Schritt noch da
                k.pfannen_teile = [*k.pfannen_teile, (t[0], t[0], t[1] * c - t[2] * si, t[1] * si + t[2] * c,
                                                      t[3] - math.degrees(self.start), t[4])]
        elif drin:
            self.teile += [[t[5], *t[1:]] for t in k.streuung(list(drin), 20, r * .85, 62)]
        k.drehung = self.start + max(0, k.dauer - self.ab) * (3.4 * .3 if topf else 5.6 * .35)

    def bild(self, q, d):
        k = self.k
        fr = (k.grill if self.topf else k.brett).copy()
        fr = kleb(fr, self.gefaess, CX, self.cy + self.dy, 1, 0, schatten=44)
        nach = max(0, q - self.ab)
        p = sanft(nach / (d - self.ab - .15))
        winkel = nach * 5.6
        tex = self.tex
        if self.stufen and nach == 0:
            nr = min(int(q / .3), len(self.stufen) - 1)
            tex = self.stufen[max(0, nr - 1)]
            tex = mische(tex, self.stufen[nr], min(1, (q - .3 * nr) / .12)) if nr else tex
        t = kreisel(tex, 9 * p, winkel * .35)
        fertig = kreisel(self.fertig, 0, winkel * .55)
        t = mische(t, fertig, sanft((p - .30) / .55)).astype(np.float32) * self.rand
        maske = self.maske
        if self.belegt and nach < .5:
            nr = min(int(q / .3), len(self.belegt) - 1)
            z = min(1, (q - .3 * nr) / .12) if nach == 0 else 1
            frei = self.belegt[max(0, nr - 1)] * (1 - z) + self.belegt[nr] * z
            maske = maske * (frei + (1 - frei) * sanft(nach / .5))
        sp = np.dstack([t * maske[..., None], maske * 255]).astype(np.uint8)
        kleb(fr, sp, CX, self.cy)
        self.schwimmt(fr, q, winkel * .35)
        # Werkzeug: Kopf kreist in der Schuessel, der Stiel zeigt nach rechts oben
        wx, wy = CX + self.r * .46 * math.cos(winkel), self.cy + self.r * .46 * math.sin(winkel)
        if nach > 0 or not self.ab:
            cv2.ellipse(fr, (int(wx), int(wy)), (74, 74), math.degrees(winkel) - 200, 0, 150,
                        tuple(int(min(255, c * 1.12)) for c in self.ziel), 7, cv2.LINE_AA)
        neig = -34 + 9 * math.cos(winkel)
        c, s = math.cos(math.radians(neig)), math.sin(math.radians(neig))
        rein = weich((q - self.ab + .3) / .3) if self.ab else 1  # Loeffel kommt erst zum Verruehren
        lg = self.werkzeug.shape[0] / 2 - 70
        kleb(fr, self.werkzeug, wx - s * lg + 700 * (1 - rein), wy - c * lg - 1100 * (1 - rein), 1, neig, schatten=30)
        if self.tropfen and q < d - .35:  # einzelne Tropfen, jeder zieht beim Aufkommen einen Ring
            tx, ty = CX - int(self.r * .42), self.cy - int(self.r * .30)
            for i in range(5):
                z = (q * 1.7 + i / 5) % 1
                if z < .8:
                    y = int(ty - 900 * (1 - (z / .8) ** 2))
                    cv2.ellipse(fr, (tx, y), (10, 19), 0, 0, 360, self.tropfen, -1, cv2.LINE_AA)
                    cv2.circle(fr, (tx - 3, y + 4), 3, (236, 246, 250), -1, cv2.LINE_AA)
                else:
                    cv2.ellipse(fr, (tx, ty), (int(14 + 190 * (z - .8)), int(10 + 130 * (z - .8))), 0, 0, 360, self.tropfen, 4, cv2.LINE_AA)
        return fr if not self.topf else k.feuer(fr, q, .8, .7)

    def schwimmt(self, fr, q, w0):
        ganz = self.start + w0
        for i, (s, x, y, w, *_) in enumerate(self.teile):
            fall = min(1, max(0, (q - .25 - .02 * i) / .22)) if self.neu and i < self.fest_ab else 1
            w0 = ganz if i >= self.fest_ab else ganz - self.start
            c, si = math.cos(w0), math.sin(w0)
            if fall > 0:
                kleb(fr, s, CX + x * c - y * si, self.cy + x * si + y * c - (1 - fall ** 2) * 800, 1, w + w0 * 57, schatten=6)


class Mengen:
    """Salat: viele Stuecke in der Schuessel, die beim Umheben durcheinanderwirbeln."""

    def __init__(self, k, zutaten, dressing=None, gar=False, sosse_drin=False, dazu=()):
        """sosse_drin: Das Dressing aus dem vorigen Schritt liegt schon in der Schuessel."""
        self.k = k
        self.gefaess = k.geraet("g_schuessel", 920)
        self.r = .37 * self.gefaess.shape[1]
        fest = [z for z in zutaten if z not in PULVER and (z not in FARBEN or k.bild("s_" + z) is not None)] or list(zutaten)
        self.teile = k.streuung(fest, 78, self.r, 122)
        for t in self.teile:
            if fest[t[4]] in (FLEISCH if gar is True else gar or ()):
                t[0] = t[5]
        self.werkzeug = k.geraet("g_loeffel", 900)
        self.dazu = [(k.stueck(z, 200)[0], i * 6.28 / 8 + .3, k.rng.uniform(-30, 30)) for i, z in enumerate((list(dazu) * 8)[:8])]
        self.dressing = bgr(dressing) if dressing else None
        self.see = None
        if sosse_drin:
            n = int(.80 * self.gefaess.shape[1]) + 8
            y, x = np.mgrid[0:n, 0:n].astype(np.float32) - n / 2
            rr, a = np.hypot(x, y) / (n / 2 - 4), np.arctan2(y, x)
            rille = np.sin(a * 2 + rr * 17) * np.clip(1.1 - rr, 0, 1) * np.clip(rr * 5, 0, 1)
            m = runde_maske(n, n / 2 - 4)[..., None]
            f = self.dressing * (1 + .11 * rille[..., None]) * np.clip(1 - .3 * np.clip((rr - .8) / .2, 0, 1), 0, 1)[..., None]
            self.see = np.dstack([np.clip(f, 0, 255) * m, m * 255]).astype(np.uint8)

    def bild(self, q, d):
        k = self.k
        fr = kleb(k.brett.copy(), self.gefaess, CX, CY, 1, 0, schatten=44)
        winkel = max(0, q - .5) * 5.2
        if self.see is not None:
            kleb(fr, self.see, CX, CY, 1, winkel * 12)
        for i, (sp, x, y, w, art, _) in enumerate(self.teile):
            fall = min(1, max(0, (q - .004 * i - .05 * art) / .22))
            if fall <= 0:
                continue
            a0, r0 = math.atan2(y, x), math.hypot(x, y)
            a = a0 + winkel * (.32 + .30 * ((i * 7) % 5) / 5)
            r = r0 + 34 * math.sin(winkel * 1.3 + i) * min(1, winkel)
            r = min(r, self.r)
            hoch = 1 + .10 * math.sin(winkel * 1.6 + i * 1.7) * min(1, winkel)
            kleb(fr, sp, CX + r * math.cos(a), CY + r * math.sin(a) - (1 - fall ** 2) * 900, hoch,
                 w + winkel * 30 * (1 if i % 2 else -1), schatten=8)
        if self.dressing is not None and q > .5:
            p = sanft((q - .5) / 1.0)
            n = int(self.r * 2.1)
            m = runde_maske(n, n / 2 - 6, 30) * (.10 + .16 * p)
            m = m * np.clip(rauschen(np.random.default_rng(3), n, n, 40) * 2.2 - .3, 0, 1.4)
            m = np.clip(m, 0, .5)[..., None]
            kleb(fr, np.dstack([self.dressing * m, m * 255]).astype(np.uint8), CX, CY, 1, winkel * 20)
        if q > .45:
            rein = weich((q - .45) / .2)
            wx, wy = CX + self.r * .5 * math.cos(winkel), CY + self.r * .5 * math.sin(winkel)
            neig = -34 + 9 * math.cos(winkel)
            c, s = math.cos(math.radians(neig)), math.sin(math.radians(neig))
            lg = self.werkzeug.shape[0] / 2 - 90
            kleb(fr, self.werkzeug, wx - s * lg + (1 - rein) * 500, wy - c * lg - (1 - rein) * 700, 1, neig, schatten=30)
        for i, (sp, w, dr) in enumerate(self.dazu):  # zum Schluss obendrauf, rund um den Rand
            f = min(1, max(0, (q - d + 1.25 - i * .06) / .22))
            if f > 0:
                kleb(fr, sp, CX + self.r * .95 * math.cos(w), CY + self.r * .95 * math.sin(w) - (1 - f * f) * 900, 1, dr, schatten=14)
        return fr


class Schneiden:
    """Das Messer schneidet die Zutat im Takt in Scheiben, die auseinanderruecken."""

    def __init__(self, k, zutaten, schnitte=6):
        self.k = k
        self.sp = k.geraet(zutaten[0], 700)
        self.messer = k.geraet("g_messer", 980)
        self.n = schnitte

    def bild(self, q, d):
        fr = self.k.brett.copy()
        h, w = self.sp.shape[:2]
        n = self.n
        takt = (d - .35) / n
        fertig = min(n, max(0, q - .15) / takt)
        voll = int(fertig)
        kanten = np.linspace(0, w, n + 2).astype(int)
        abstand = 26
        x0 = CX - w / 2 - abstand * n / 2
        for i in range(n + 1):
            teil = self.sp[:, kanten[i]:kanten[i + 1]]
            # Alles rechts vom letzten Schnitt haengt noch zusammen
            offen = sum(1 for j in range(min(i, voll))) + (weich((fertig - voll) * 2 - 1) if i > voll and fertig % 1 > .5 else 0)
            kipp = 3.5 * ((i % 2) * 2 - 1) if i < voll else 0
            kleb(fr, teil, x0 + (kanten[i] + kanten[i + 1]) / 2 + abstand * offen, CY + 20, 1, kipp, schatten=22)
        if voll < n or q < d - .15:
            i = min(n - 1, voll)
            ph = fertig % 1 if voll < n else 0
            hub = abs(math.cos(ph * math.pi))
            x = x0 + kanten[i + 1] + abstand * (i + .5)
            kleb(fr, self.messer, x + 6, CY - 150 - 230 * hub, 1, 4 - 8 * hub, gx=.62, schatten=26)
        return fr


class Halbieren:
    """Das Messer teilt etwas laengs, die Haelften klappen auf und zeigen die Schnittflaeche."""

    def __init__(self, k, zutaten, zu, groesse=800):
        self.k = k
        ganz, halb = k.geraet(zutaten[0], groesse), k.geraet(zu, groesse)
        m, n = ganz.shape[1] // 2, halb.shape[1] // 2
        self.ganz, self.halb = (ganz[:, :m], ganz[:, m:]), (halb[:, :n], halb[:, n:])
        self.messer = k.geraet("g_messer", 980)

    def bild(self, q, d):
        fr = self.k.brett.copy()
        schnitt = sanft((q - .2) / (d * .5 - .3))
        auf = sanft((q - d * .5) / .5)
        for i, r in enumerate((-1, 1)):
            vorn = auf < .5  # erst die Aussenseite, nach dem Umklappen die Schnittflaeche
            sp = (self.ganz if vorn else self.halb)[i]
            kleb(fr, sp, CX + r * (sp.shape[1] / 2 * (1 - auf if vorn else 1) + 26 * auf + 4 * schnitt), CY, 1, r * 1.2 * schnitt * (1 - auf), gx=max(.05, abs(math.cos(math.pi * auf))),
                 schatten=28)
        weg = sanft((q - d * .5 + .05) / .25)
        if weg < 1:
            saege = 26 * math.sin(q * 22) * (0 < schnitt < 1)
            kleb(fr, self.messer, CX + 700 * weg, CY - 880 + 620 * schnitt + saege - 500 * weg, 1, 0, gx=.62, schatten=26)
        return fr


class Betraeufeln:
    """Ein Loeffel laesst Dressing, Honig oder Sirup in duennen Faeden darueberlaufen."""

    def __init__(self, k, zutaten, farbe, gar=True, grill=False, groesse=820, bahnen=7):
        self.k, self.grill, self.farbe = k, grill, bgr(farbe)
        self.sp = k.gegart(zutaten[0], groesse, False) if gar else k.geraet(zutaten[0], groesse)
        self.loeffel = k.geraet("g_loeffel", 760)
        h, w = self.sp.shape[:2]
        z = np.linspace(0, 1, 260)
        welle = np.sin(z * bahnen * math.pi - math.pi / 2)
        self.weg = np.stack([w * (.5 + .47 * welle), h * (.10 + .78 * z) + 9 * np.sin(z * 61)], 1)
        self.dick = 11 + 5 * np.sin(z * 47) + 8 * np.abs(welle) ** 6
        k.stand[zutaten[0] + ("_gar" if gar else "")] = self.lage(1.0)

    def lage(self, p):
        h, w = self.sp.shape[:2]
        m, licht = np.zeros((h, w), np.uint8), np.zeros((h, w), np.uint8)
        n = int(p * (len(self.weg) - 1))
        for a, b, g in zip(self.weg[:n], self.weg[1:n + 1], self.dick):
            pa, pb = tuple(int(c) for c in a), tuple(int(c) for c in b)
            cv2.line(m, pa, pb, 255, int(g * 1.6), cv2.LINE_AA)
            cv2.line(licht, (pa[0] - 3, pa[1] - 4), (pb[0] - 3, pb[1] - 4), 255, max(1, int(g * .35)), cv2.LINE_AA)
        al = self.sp[..., 3:].astype(np.float32) / 255
        m = cv2.GaussianBlur(m, (0, 0), 1.4)[..., None].astype(np.float32) / 255 * .93
        licht = cv2.GaussianBlur(licht, (0, 0), 1.6)[..., None].astype(np.float32) / 255
        f = self.sp[..., :3] * (1 - m) + np.clip(self.farbe + 74 * licht, 0, 255) * m * al
        return np.dstack([np.clip(f, 0, 255), al * 255]).astype(np.uint8)

    def bild(self, q, d):
        k = self.k
        p = min(1, max(0, (q - .25) / (d - .85)))
        fr = kleb((k.grill if self.grill else k.brett).copy(), self.lage(p), CX, CY, 1, 0, schatten=34)
        h, w = self.sp.shape[:2]
        x, y = self.weg[int(p * (len(self.weg) - 1))]
        x, y = CX - w / 2 + x, CY - h / 2 + y
        weg = sanft((q - d + .6) / .3)
        if 0 < p < 1:
            cv2.line(fr, (int(x), int(y)), (int(x), int(y - 105)), tuple(int(c) for c in self.farbe), 13, cv2.LINE_AA)
        if weg < 1:
            neig, lg = -52, self.loeffel.shape[0] / 2 - 60
            c, s = math.cos(math.radians(neig)), math.sin(math.radians(neig))
            kleb(fr, self.loeffel, x - s * lg + 700 * weg, y - 120 - c * lg - 500 * weg - 700 * (1 - weich(q / .25)), 1, neig, schatten=26)
        return k.feuer(fr, q, 1.0) if self.grill else fr


class Spiess:
    """Stuecke werden im Takt auf Metallspiesse gesteckt."""

    def __init__(self, k, zutaten, anzahl=6, spiesse=2, groesse=172):
        self.k = k
        self.m, self.n = spiesse, anzahl
        self.gr = groesse
        paare = [[k.stueck(zutaten[(i + j) % len(zutaten)], groesse * k.rng.uniform(.94, 1.08))
                       for i in range(anzahl)] for j in range(spiesse)]
        self.teile, self.gar = ([[p[g] for p in z] for z in paare] for g in (0, 1))
        stab = np.zeros((44, 1010, 4), np.uint8)
        for y, g in ((15, 120), (19, 214), (23, 168), (27, 92)):
            cv2.line(stab, (74, y), (990, y), (g, g, g, 255), 4, cv2.LINE_AA)
        cv2.circle(stab, (42, 21), 17, (176, 176, 176, 255), 6, cv2.LINE_AA)
        cv2.circle(stab, (42, 21), 18, (96, 96, 96, 255), 2, cv2.LINE_AA)
        self.stab = stab

    def reihe(self, j):
        return CY + (j - (self.m - 1) / 2) * (self.gr * 1.6)

    def bild(self, q, d):
        fr = self.k.brett.copy()
        gesamt = self.m * self.n
        takt = (d - .45) / gesamt
        for j in range(self.m):
            y = self.reihe(j)
            kleb(fr, self.stab, CX, y, 1, 0, schatten=16)
            for i in range(self.n):
                # abwechselnd auf beide Spiesse
                nr = i * self.m + j
                p = min(1, max(0, (q - nr * takt) / .28))
                if p <= 0:
                    continue
                ziel = 190 + (self.n - 1 - (self.n - 1 - i)) * self.gr * .80 + 30
                x = ziel + (1240 - ziel) * (1 - weich(p))
                ruck = 7 * math.exp(-(q - nr * takt - .28) * 14) if p == 1 else 0
                kleb(fr, self.teile[j][i], x - ruck, y, 1, 0, schatten=12)
                if p < 1:
                    cv2.line(fr, (int(min(1040, x + self.gr * .4)), int(y)), (1040, int(y)), (190, 190, 190), 5, cv2.LINE_AA)
        return fr


class SpiessGrill(Spiess):
    """Die gesteckten Spiesse liegen ueber der Glut, werden gedreht und braun."""

    def __init__(self, k, zutaten, anzahl=6, spiesse=3, groesse=158):
        super().__init__(k, zutaten, anzahl, spiesse, groesse)

    def bild(self, q, d):
        fr = self.k.grill.copy()
        p = sanft(q / (d - .3))
        for j in range(self.m):
            y = self.reihe(j) * .94 + CY * .06
            kleb(fr, self.stab, CX, y, 1, 0, schatten=16)
            w = max(0, q - .5 - j * .14) * 2.4
            hoehe = .80 + .20 * abs(math.cos(w * math.pi)) if q < d - .3 else 1
            for i in range(self.n):
                sp = mische(self.teile[j][i], self.gar[j][i], min(1, p * 1.1))
                kleb(fr, sp, 220 + i * self.gr * .86, y, 1, 0, gy=hoehe, schatten=12)
        return self.k.feuer(fr, q)


class Wenden:
    """Fleisch, Fisch oder Gemuese liegt auf dem Rost, wird gewendet und bekommt Farbe."""

    def __init__(self, k, zutaten, anzahl=1, streifen=True, groesse=None, zange=True):
        self.k = k
        gr = groesse or (820 if anzahl == 1 else 560 if anzahl == 2 else 470)
        self.roh = k.geraet(zutaten[0], gr)
        self.gar = k.gegart(zutaten[0], gr, streifen)
        k.stand[zutaten[0] + "_gar"] = self.gar
        self.halb = mische(self.roh, gebraten(self.roh, k.rng, zutaten[0] in FLEISCH, False), .35)
        self.orte = {1: [(CX, CY)], 2: [(CX - 30, CY - 220), (CX + 30, CY + 220)],
                     3: [(300, CY - 200), (780, CY - 200), (540, CY + 200)],
                     4: [(290, CY - 210), (790, CY - 210), (290, CY + 230), (790, CY + 230)]}[anzahl]
        self.zange = k.geraet("g_zange", 900) if zange else None

    def bild(self, q, d):
        fr = self.k.grill.copy()
        mitte = d * .48
        for i, (x, y) in enumerate(self.orte):
            t0 = mitte - .2 + i * .12
            f = sanft((q - t0) / .4)
            c = math.cos(math.pi * f)
            hub = math.sin(math.pi * f)
            sp = mische(self.roh, self.halb, sanft(q / max(.1, t0))) if f < .5 else self.gar
            rein = weich((q + .05) / .22)
            kleb(fr, sp, x, y - 90 * hub - (1 - rein) * 260, (1 + .10 * hub) * (1.15 - .15 * rein), 0,
                 gy=max(.06, abs(c)), schatten=int(20 + 30 * hub))
            if self.zange is not None and -.35 < q - t0 < .62:
                a = weich((q - t0 + .35) / .3) * (1 - weich((q - t0 - .32) / .3))
                kleb(fr, self.zange, x + 300 + (1 - a) * 600, y - 330 - 90 * hub - (1 - a) * 420, 1, -38, schatten=24)
        return self.k.feuer(fr, q + 1, .9)


class Garen:
    """Etwas gart langsam: Rauch huellt es ein, danach liegt es fertig da."""

    def __init__(self, k, zutaten, groesse=840, zu=None, rub=False, fertig=False, bett=(), davor=None):
        """bett: Gemuese in der Schale darunter. davor: Bild, das vorn im Feuer liegt (Holzscheite)."""
        self.k = k
        self.schale = k.geraet("g_schale", 1040) if bett else None
        self.bett = k.streuung(list(bett), 60, 1.0, 128) if bett else []
        self.davor = k.geraet(davor, 560) if davor else None
        self.roh = k.geraet(zutaten[0], groesse)
        self.gar = k.geraet(zu, groesse) if zu else k.gegart(zutaten[0], groesse, False)
        if self.gar.shape[0] > self.gar.shape[1] * 1.3 and self.roh.shape[1] > self.roh.shape[0] * 1.3:
            self.gar = cv2.rotate(self.gar, cv2.ROTATE_90_CLOCKWISE)  # hochkant freigestellt: liegen lassen wie roh
        if fertig:  # schon angegrillt, zieht nur noch indirekt durch
            self.roh = self.gar
        if rub and zutaten[0] in k.krumen:  # Gewuerz ist nach dem Raeuchern noch da, nur dunkler
            sp, farben, r = self.gar.copy(), k.krumen[zutaten[0]], k.rng
            h, w = sp.shape[:2]
            for x, y, f in zip(r.uniform(0, w, 1100), r.uniform(0, h, 1100), farben[r.integers(0, len(farben), 1100)]):
                if sp[int(y), int(x), 3] > 220:
                    cv2.circle(sp, (int(x * 8), int(y * 8)), int(r.uniform(18, 42)), (*(int(c * .55) for c in f), 255), -1,
                               cv2.LINE_AA, 3)
            self.gar = k.stand[zu or zutaten[0] + "_gar"] = sp
        n = 1000
        y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n - .5
        m = np.clip(1 - np.hypot(x, y) / .48, 0, 1) ** .8 * 1.5
        m = np.clip(m * (cv2.GaussianBlur(rauschen(k.rng, n, n, 120) + rauschen(k.rng, n, n, 50) * .5, (0, 0), 12)), 0, 1)
        self.wolke = np.dstack([np.ones((n, n, 3)) * np.array([176, 186, 196]) * m[..., None], m * 255]).astype(np.uint8)

    def bild(self, q, d):
        fr = self.k.grill.copy()
        mitte = d * .5
        rein = weich((q + .05) / .22)
        dichte = math.exp(-((q - mitte) / .30) ** 2)
        gr = .96 + .05 * q / d
        x = sanft((q - mitte + .12) / .24)
        if self.schale is not None:
            kleb(fr, self.schale, CX, CY, 1, 0, schatten=40)
            h, w = self.schale.shape[:2]
            for roh, px, py, dr, _, gar in self.bett:
                kleb(fr, mische(roh, gar, x), CX + px * w * .40, CY + py * h * .38, 1, dr, schatten=8)
        if self.davor is not None:
            kleb(fr, self.davor, CX, 1610, 1, 0, schatten=30)
        for sp, deck in ((self.roh, 1 if x < .5 else 2 - 2 * x), (self.gar, min(1, 2 * x))):
            if deck > 0:
                kleb(fr, sp, CX, CY - (1 - rein) * 260, gr, 0, schatten=34, deck=deck)
        for i in range(3):
            if dichte > .03:
                kleb(fr, self.wolke, CX + (i - 1) * 170, CY + 40 - 150 * (q - mitte) + (i % 2) * 60, 1 + .3 * (q - mitte), i * 120 + q * 22,
                     deck=min(1, dichte * 1.15))
        return self.k.feuer(fr, q, 1.5)


class Dampfgaren:
    """Stundenlang zugedeckt garen: in der Schale unter Alufolie oder im Papier, dazu laeuft eine Uhr im Zeitraffer."""

    def __init__(self, k, zutaten, zu=None, papier=None):
        self.k = k
        gr = 800 if papier else 610
        self.vor = k.geraet(zutaten[0], gr)
        self.nach = k.geraet(zu or zutaten[0] + "_gar", gr)
        self.schale = None if papier else k.geraet("g_schale", 960)
        self.deckel = k.geraet(papier or "g_folie", 900 if papier else 985)
        n = 420
        m = runde_maske(n, n * .20, n * .55) * np.clip(rauschen(k.rng, n, n, 70) * 1.3 - .1, 0, 1)
        self.wolke = np.dstack([np.ones((n, n, 3)) * np.array([206, 212, 218]) * m[..., None], m * 255]).astype(np.uint8)
        self.quellen = [(k.rng.uniform(-430, 430), k.rng.choice([-1, 1]), k.rng.uniform(0, 1)) for _ in range(12)]

    @staticmethod
    def uhr(fr, x, y, r, p):
        """Kleine Uhr, deren Zeiger mehrere Stunden durchlaufen."""
        for rad, f in ((r + 9, (30, 34, 40)), (r, (214, 240, 255))):
            cv2.circle(fr, (x, y), rad, f, -1, cv2.LINE_AA)
        for i in range(12):
            c, s = math.cos(i * math.pi / 6), math.sin(i * math.pi / 6)
            cv2.line(fr, (int(x + r * .80 * c), int(y + r * .80 * s)), (int(x + r * .92 * c), int(y + r * .92 * s)),
                     (40, 46, 56), 5 if i % 3 == 0 else 3, cv2.LINE_AA)
        for runden, lang, dick, f in ((5 / 12, .52, 10, (30, 34, 40)), (5, .76, 6, (66, 122, 255))):
            a = 2 * math.pi * runden * p - math.pi / 2
            cv2.line(fr, (x, y), (int(x + r * lang * math.cos(a)), int(y + r * lang * math.sin(a))), f, dick, cv2.LINE_AA)
        cv2.circle(fr, (x, y), 9, (30, 34, 40), -1, cv2.LINE_AA)

    def bild(self, q, d):
        k = self.k
        fr = k.grill.copy()
        zu, auf = .55, d - .75
        if self.schale is not None:
            kleb(fr, self.schale, CX, CY, 1, 0, schatten=40)
        rein = weich((q + .05) / .22)
        kleb(fr, self.vor if q < (zu + auf) / 2 else self.nach, CX, CY - (1 - rein) * 260, 1, 0, schatten=18)
        p = min(1, max(0, (q - zu + .22) / .22))
        weg = sanft((q - auf) / .35)
        if p > 0 and weg < 1:
            puls = 1 + .012 * math.sin(q * 17) * (p == 1)
            kleb(fr, self.deckel, CX + 420 * weg, CY - (1 - p * p) * 900 - 1000 * weg, (1.15 - .15 * p) * puls, 14 * weg, schatten=30)
        for x, seite, ph in self.quellen:  # Dampf zieht am Rand heraus, beim Oeffnen eine Schwade
            z = (q * 1.3 + ph) % 1
            stark = min(1, max(0, (q - zu) / .4)) * math.sin(math.pi * z) * (1 if q < auf else 1.5 * max(0, 1 - (q - auf) / .6))
            if stark > .04:
                kleb(fr, self.wolke, CX + x, CY + seite * 290 - 260 * z, .7 + .9 * z, 90 * ph, deck=min(1, .75 * stark))
        fr = k.feuer(fr, q, 1.0, .8)
        if q > zu:
            self.uhr(fr, 900, 1490, int(92 * weich((q - zu) / .2)) + 1, sanft((q - zu) / (auf - zu)))
        return fr


class Beilagen:
    """Zwei Schuesseln: Beilagen getrennt voneinander wuerzen (Knoblauch, Salz und Pfeffer fallen darueber)."""

    def __init__(self, k, zutaten, dazu=("knoblauch",)):
        self.k = k
        self.schale = k.geraet("g_schuessel", 610)
        self.orte = [(CX - 195, CY - 265), (CX + 195, CY + 245)]
        self.lagen = [k.streuung([z], 24, 190, 118) for z in zutaten[:2]]
        self.oben = [k.streuung(list(dazu), 9, 180, 48) for _ in self.lagen]
        self.krume = [(k.rng.uniform(-185, 185), k.rng.uniform(-185, 185), k.rng.uniform(2, 5), k.rng.random() < .5) for _ in range(150)]

    def bild(self, q, d):
        fr = self.k.brett.copy()
        dreh = 26 * sanft((q - 1.1) / (d - 1.2))  # zum Schluss durchschwenken
        c, si = math.cos(math.radians(dreh)), math.sin(math.radians(dreh))
        for (ox, oy), lage, oben in zip(self.orte, self.lagen, self.oben):
            kleb(fr, self.schale, ox, oy, 1, 0, schatten=36)
            for start, takt, teile in ((0, .012, lage), (.6, .03, oben)):
                for i, (sp, x, y, w, *_) in enumerate(teile):
                    f = min(1, max(0, (q - start - takt * i) / .2))
                    if f > 0:
                        kleb(fr, sp, ox + x * c - y * si, oy + x * si + y * c - (1 - f * f) * 800, 1, w - dreh, schatten=8)
            for i, (x, y, g, hell) in enumerate(self.krume):
                if math.hypot(x, y) < 185 and q > .7 + i * .004:
                    cv2.circle(fr, (int(ox + x * c - y * si), int(oy + x * si + y * c)), int(g),
                               (235, 240, 244) if hell else (30, 34, 40), -1, cv2.LINE_AA)
        return fr


class Platte:
    """Plancha mit festen Plaetzen: links und rechts die Beilagen, vorne der Fisch. Was schon liegt, bleibt liegen."""

    ORTE = [(-225, -215), (225, -215)]

    def __init__(self, k, zutaten, neu=(), haupt=None, gar_von=0.0, gar_bis=1.0, brett=False, dazu=()):
        self.k, self.neu, self.haupt, self.von, self.bis, self.brett = k, neu, haupt, gar_von, gar_bis, brett
        self.platte = k.geraet("g_plancha", 1030)
        merk = k.stand.setdefault("_platte", {})
        self.lagen = []
        for z in zutaten:
            if z == haupt:
                if z not in merk:
                    roh = k.geraet(z, 620)
                    gar = k.gegart(z, 620, False)
                    if gar.shape[0] > gar.shape[1] * 1.3:  # hochkant freigestellt: quer legen wie das rohe Stueck
                        gar = cv2.rotate(gar, cv2.ROTATE_90_CLOCKWISE)
                    merk[z] = (roh, gar)
                self.stueck = merk[z]
                continue
            if z not in merk:
                if len(self.lagen) < 2:
                    ox, oy = self.ORTE[len(self.lagen)]
                    plaetze = [(ox + (i % 3 - 1) * 128, oy + (i // 3 - 1) * 122) for i in range(9)]
                else:  # Garnitur auf und neben dem Hauptstueck
                    plaetze = [(-300, 330), (-95, 215), (85, 250), (300, 330)]
                gr = 118 if len(self.lagen) < 2 else 170
                merk[z] = [(*k.stueck(z, gr), x + k.rng.uniform(-20, 20), y + k.rng.uniform(-20, 20), k.rng.uniform(-60, 60))
                           for x, y in plaetze]
                if len(self.lagen) < 2:
                    for d in dazu:  # Knoblauch vom Wuerzen haengt noch daran
                        merk[z] += [(*k.stueck(d, 44), ox + k.rng.uniform(-170, 170), oy + k.rng.uniform(-160, 160),
                                     k.rng.uniform(0, 360)) for _ in range(6)]
            self.lagen.append((z, merk[z]))

    def bild(self, q, d):
        fr = (self.k.brett if self.brett else self.k.grill).copy()
        if not self.brett:
            kleb(fr, self.platte, CX, CY, 1, 0, schatten=40)
        p = self.von + (self.bis - self.von) * sanft((q - .3) / (d - .5))

        garnitur = self.lagen[2:]  # Zitrone bleibt frisch

        def beilagen(lagen):
            for z, teile in lagen:
                j = list(self.neu).index(z) if z in self.neu else -1
                for i, (roh, gar, x, y, w) in enumerate(teile):
                    f = min(1, max(0, (q - .08 - .45 * j - .03 * i) / .2)) if j >= 0 else 1
                    if f > 0:
                        kleb(fr, mische(roh, gar, p if lagen is not garnitur else 0), CX + x, CY + y - (1 - f * f) * 900, 1.25 - .25 * f, w, schatten=12)
        beilagen(self.lagen[:2])
        if self.haupt:
            f, wende, hub = 1, 1.0, 0
            if self.haupt in self.neu:  # auflegen, nach laengerer Zeit einmal wenden
                f = min(1, max(0, (q - .1) / .22))
                wende = sanft((q - d * .58) / .4)
                hub = math.sin(math.pi * wende)
            if f > 0:
                kleb(fr, self.stueck[wende > .5], CX, CY + 255 - (1 - f * f) * 900 - 170 * hub, 1 + .1 * hub, 0,
                     gy=max(.06, abs(math.cos(math.pi * wende))), schatten=int(20 + 30 * hub))
        beilagen(garnitur)
        return fr if self.brett else self.k.feuer(fr, q, 1.2, .8)


class Abtropfen:
    """Angebratenes kommt aus der Pfanne auf Kuechenpapier: Stueck fuer Stueck im Bogen, das Bratfett bleibt."""

    def __init__(self, k, zutaten):
        self.k = k
        self.pf = k.geraet("g_pfanne", 1320)
        self.papier = k.geraet("g_kuechenpapier", 560)
        self.teile = k.pfannen_teile or [(t[0], t[5], *t[1:5]) for t in k.streuung(list(zutaten), 40, 300, 104)]
        self.ziele = [(k.rng.normal(0, 95), k.rng.normal(0, 85), k.rng.uniform(-90, 90)) for _ in self.teile]
        self.fett = [(k.rng.uniform(0, 6.28), math.sqrt(k.rng.uniform(0, .8)), k.rng.uniform(8, 34)) for _ in range(26)]
        k.pfannen_teile = None

    def bild(self, q, d):
        fr = self.k.grill.copy()
        z = sanft(q / .35)  # Pfanne rueckt zur Seite und macht dem Papier Platz
        g = 1 - .34 * z
        h = self.pf.shape[0]
        px, py = CX + 150 * z, CY - 70 + 330 * z
        kleb(fr, self.pf, px, py + (.5 - .347) * h * g, g, 0, schatten=40)
        for a, r, gr in self.fett:
            x, y = int(px + .25 * h * g * r * math.cos(a)), int(py + .25 * h * g * r * math.sin(a))
            cv2.ellipse(fr, (x, y), (int(gr * g), int(gr * g * .8)), 0, 0, 360, (44, 74, 98), 2, cv2.LINE_AA)
        ox, oy = CX - 190, CY - 330
        kleb(fr, self.papier, ox, oy - 900 * (1 - z), 1, -6, schatten=26)
        takt = (d - .95) / len(self.teile)
        for i, ((_, gar, x, y, dr, _), (tx, ty, tw)) in enumerate(zip(self.teile, self.ziele)):
            f = sanft((q - .38 - takt * i) / .3)
            kleb(fr, gar, (px + x * g) * (1 - f) + (ox + tx) * f,
                 (py + y * g) * (1 - f) + (oy + ty) * f - 170 * math.sin(math.pi * f), g * (1 - f) + .8 * f, dr + (tw - dr) * f,
                 schatten=int(6 + 20 * math.sin(math.pi * f)))
        return self.k.feuer(fr, q, .8, .6)


class Formen:
    """Aus dem einen wird das andere: zusammendruecken, aufspringen (Patty formen, Rolle fuellen ...)."""

    def __init__(self, k, zutaten, zu, groesse=780, glasur=None):
        self.k = k
        self.a, self.b = k.geraet(zutaten[0], groesse), k.geraet(zu, groesse)
        if glasur:  # Glasur aus dem vorigen Schritt bleibt drauf
            f = self.b.astype(np.float32)
            f[..., :3] = f[..., :3] * .66 + bgr(glasur) * .36 * f[..., 3:] / 255
            self.b = k.stand[zu] = np.clip(f, 0, 255).astype(np.uint8)

    def bild(self, q, d):
        fr = self.k.brett.copy()
        m = d * .5
        if q < m:
            p = sanft((q - m + .35) / .35)
            huepf = .04 * math.sin(q * 22) * (1 - p) * math.exp(-q * 3)
            return kleb(fr, self.a, CX, CY + 120 * p, 1, 0, gx=(1 - .35 * p) - huepf, gy=1 - .72 * p + huepf, schatten=30)
        z = q - m
        f = 1 + .22 * math.exp(-z * 7) * math.cos(z * 24)
        return kleb(fr, self.b, CX, CY, 1, 0, gx=f, gy=2 - f if z > .06 else .45, schatten=30)


class Belegen:
    """Zutaten fallen auf eine Unterlage (Brot, Feta, Kaese, Salat)."""

    def __init__(self, k, zutaten, teile=22, groesse=92, breit=.30, hoch=.26, grill=False, unterlage=820,
                 bleibt=True, gegart=True):
        self.k, self.grill = k, grill
        self.unten = k.geraet(zutaten[0], unterlage)
        h, w = self.unten.shape[:2]
        self.teile = [(sp, x * w * breit, y * h * hoch, dr, art) for sp, x, y, dr, art, _ in
                      k.streuung(zutaten[1:], teile, 1.0, groesse)]
        for name in (zutaten[0], zutaten[0] + "_gar")[:1 + gegart] if bleibt else ():
            if k.bild(name) is None:
                continue
            sp = k.geraet(name, unterlage)
            hh, ww = sp.shape[:2]
            flaeche = np.zeros((H, W, 4), np.uint8)
            flaeche[:hh, :ww] = sp
            for t, x, y, dr, _ in self.teile:
                flaeche = lege(flaeche, t, ww / 2 + x, hh / 2 + y, dr)
            k.stand[name] = flaeche[:hh, :ww].copy()

    def bild(self, q, d):
        fr = kleb((self.k.grill if self.grill else self.k.brett).copy(), self.unten, CX, CY, 1, 0, schatten=34)
        for i, (sp, x, y, dr, art) in enumerate(self.teile):
            p = min(1, max(0, (q - .12 - art * .28 - i * .028) / .22))
            if p > 0:
                kleb(fr, sp, CX + x, CY + y - (1 - p * p) * 850, 1.25 - .25 * p, dr, schatten=10)
        return self.k.feuer(fr, q) if self.grill else fr


class Pfanne:
    """Gusspfanne auf dem Grill: Stuecke brutzeln, werden geschwenkt und braun; auf Wunsch mit Kaesekruste."""

    def __init__(self, k, zutaten, ganz=None, zu=None, sosse=None, kruste=False, gar=True, teile=40, groesse=104,
                 wurf=True, drin=False, unten=(), dazu=(), giessen=None):
        """drin: alles liegt noch so in der Pfanne wie am Ende des vorigen Schritts.
        giessen: Zutat, mit der abgeloescht wird (Glas kippt, Fluessigkeit laeuft hinein, es dampft)."""
        self.k = k
        self.drin = drin
        self.dazu = [t[:4] for t in k.streuung(list(dazu), 9 * len(dazu), .21 * 1320, 110 if "rosmarin" in dazu else 58)] if dazu else []
        self.unten = [(t[5], *t[1:4]) for t in k.streuung(list(unten), 20, .23 * 1320, 62)] if unten else []
        self.pf = k.geraet("g_pfanne", 1320)
        h, w = self.pf.shape[:2]
        self.dy = (.5 - .347) * h
        self.r = .272 * h
        self.kruste = kruste
        self.sosse = None
        if sosse:
            n = int(self.r * 2) + 6
            m = runde_maske(n, self.r, 6)[..., None]
            rau = rauschen(k.rng, n, n, 40)[..., None]
            self.sosse = np.dstack([np.clip(bgr(sosse) * (.86 + .28 * rau), 0, 255) * m, m * 255]).astype(np.uint8)
            fein = np.clip(rauschen(k.rng, n, n, 34)[..., None] * 1.5 - .25, 0, 1) * m * .62
            self.zug = np.dstack([np.clip(bgr(sosse) * 1.04, 0, 255) * fein, fein * 255]).astype(np.uint8)
        self.ganz = None
        fest = [z for z in zutaten if z not in PULVER and z != "oel"]
        if ganz:
            sp = k.geraet(ganz, int(self.r * 1.5))
            self.ganz = (sp, k.geraet(zu, int(self.r * 1.5)) if zu else k.gegart(ganz, int(self.r * 1.5), False) if gar else sp)
            fest = [z for z in fest if z != ganz]
            if not wurf:
                a, b = self.ganz
                self.ganz = (a, cv2.resize(b, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA))
        self.wurf = wurf
        self.teile = []
        for sp, x, y, dr, art, fertig in (k.streuung(fest, teile, self.r * .86, groesse) if fest else []):
            self.teile.append((sp, fertig if gar else sp, x, y, dr, art))
        if ganz:
            self.teile = [t for t in self.teile if math.hypot(t[2], t[3]) > self.r * .60]
        if drin and k.pfannen_teile:
            self.teile = [(t[1], *t[1:]) for t in k.pfannen_teile]  # schon angebraten
        k.pfannen_teile, k.drehung = self.teile, 0
        self.glas = None
        if giessen:
            self.glas, self.strahl = k.geraet(giessen, 400), tuple(int(c) for c in bgr(FARBEN[giessen]))
            n = int(self.r * 2) + 6
            x, y = np.meshgrid(np.arange(n) - n / 2, np.arange(n) - n / 2)
            self.weite = np.hypot(x, y) / self.r + .22 * (rauschen(k.rng, n, n, 70) - .5)
            self.nass = (np.array(self.strahl, np.float32) * (.80 + .4 * rauschen(k.rng, n, n, 60)[..., None])).clip(0, 255)
            self.rund = runde_maske(n, self.r, 6)
            m = runde_maske(420, 84, 230) * np.clip(rauschen(k.rng, 420, 420, 70) * 1.3 - .1, 0, 1)
            self.wolke = np.dstack([np.ones((420, 420, 3)) * 212 * m[..., None], m * 255]).astype(np.uint8)
        if kruste:
            n = int(self.r * 2) + 6
            rau = rauschen(k.rng, n, n, 34) * .6 + rauschen(k.rng, n, n, 11) * .4
            f = np.where(rau[..., None] > .62, np.array([34, 88, 158], np.float32), np.array([96, 192, 244], np.float32))
            f = cv2.GaussianBlur(f, (0, 0), 5) * (.84 + .3 * rau[..., None])
            m = runde_maske(n, self.r * .97, 14)[..., None]
            self.kruste_bild = np.dstack([np.clip(f, 0, 255) * m, m * 255]).astype(np.uint8)
        self.blasen = [(k.rng.uniform(0, 6.28), k.rng.uniform(.2, .95), k.rng.uniform(0, 1)) for _ in range(34)]

    def bild(self, q, d):
        k = self.k
        fr = k.grill.copy()
        p = sanft(q / (d - .3))
        sw = 26 * math.sin(q * 9) * sanft((q - .5) / .3) * (1 - sanft((q - d + .5) / .4)) * (0 if self.kruste or self.drin else 1)
        px, py = CX + sw, CY - 70
        kleb(fr, self.pf, px, py + self.dy, 1, 0, schatten=40)
        if self.sosse is not None:
            kleb(fr, self.sosse, px, py)
        if self.glas is not None and q > .5:
            m = np.clip(((q - .5) / .9 * 1.35 - self.weite) / .10, 0, 1) * self.rund * .86
            kleb(fr, np.dstack([self.nass * m[..., None], m * 255]).astype(np.uint8), px, py)
        for sp, x, y, dr in self.unten:  # liegt schon in der Sosse
            kleb(fr, sp, px + x, py + y, 1, dr, schatten=6)
        for a, r, ph in self.blasen:
            s = (q * 2.6 + ph) % 1
            c = int(190 * (1 - s))
            cv2.circle(fr, (int(px + self.r * r * math.cos(a)), int(py + self.r * r * math.sin(a))), int(3 + 9 * s),
                       (c, c, c), 1, cv2.LINE_AA)
        if self.ganz:
            rein = 1 if self.drin else weich(q / .22)
            f = sanft((q - d * .5 + .25) / .5) if self.wurf else 0  # in der Mitte hochwerfen und wenden
            hub = math.sin(math.pi * f)
            kleb(fr, self.ganz[f > .5] if self.wurf else mische(*self.ganz, p), px, py - (1 - rein) * 500 - 210 * hub, 1 + .12 * hub, 0,
                 gy=max(.06, abs(math.cos(math.pi * f))), schatten=int(16 + 30 * hub))
        for i, (roh, gar, x, y, dr, art) in enumerate(self.teile):
            fall = 1 if self.drin else min(1, max(0, (q - .10 * art - .005 * i) / .2))
            if fall <= 0:
                continue
            wirf = max(0, math.sin(q * 9 + i * .9)) * abs(sw) * 1.6
            x2, y2 = x - sw * .8 * math.sin(i), y - wirf
            kleb(fr, mische(roh, gar, min(1, p)), px + x2, py + y2 - (1 - fall ** 2) * 700, 1, dr + sw * 2 * (i % 3 - 1),
                 schatten=8)
        if self.sosse is not None and self.teile:  # Sosse legt sich ueber alles
            kleb(fr, self.zug, px, py, deck=1 if self.drin else sanft((q - .5) / .9))
        for i, (sp, x, y, dr) in enumerate(self.dazu):
            fall = min(1, max(0, (q - d * .42 - .018 * i) / .2))
            if fall > 0:
                kleb(fr, sp, px + x, py + y - (1 - fall ** 2) * 700, 1, dr, schatten=6)
        if self.glas is not None:
            kipp = sanft((q - .1) / .4) * (1 - sanft((q - d + .55) / .35))
            gx, gy = CX + 350, CY - 330 - 600 * (1 - weich(q / .3)) - 900 * sanft((q - d + .4) / .4)
            if .45 < q < d - .5:
                dick = int(26 * min(1, (q - .45) / .1, (d - .5 - q) / .1)) + 1
                pts = [(int(gx - 185 - 95 * z), int(gy + 40 + 250 * z * z)) for z in np.linspace(0, 1, 14)]
                cv2.polylines(fr, [np.array(pts, np.int32)], False, self.strahl, dick, cv2.LINE_AA)
                cv2.polylines(fr, [np.array(pts, np.int32) - (dick // 4, 0)], False,
                              tuple(min(255, c + 60) for c in self.strahl), max(1, dick // 5), cv2.LINE_AA)
            kleb(fr, self.glas, gx, gy, 1, 96 * kipp, schatten=26)
            for i in range(7):
                z = (q * .9 + i / 7) % 1
                st = min(1, max(0, (q - .6) / .3)) * math.sin(math.pi * z) * .8
                if st > .04:
                    kleb(fr, self.wolke, px + (i - 3) * 95, py - 420 * z, .8 + z, i * 50, deck=min(1, st))
        if self.kruste:
            kleb(fr, self.kruste_bild, px, py, .97, 0, deck=sanft((q - .55) / (d - .9)) * .60)
        return k.feuer(fr, q, 1.1, .8)


class Topf:
    """Dutch Oven: Zutaten fallen Schicht fuer Schicht hinein, dann kommt der Deckel drauf."""

    def __init__(self, k, zutaten, deckel=True, gar=False, drin=False, giessen=None, uhr=False):
        """drin: Der Inhalt vom vorigen Schritt liegt noch im Topf. giessen: Sosse laeuft am Ende darueber."""
        self.k, self.zeigt_uhr = k, uhr
        self.topf = k.geraet("g_topf", 1040)
        self.r = .325 * self.topf.shape[1]
        self.deckel = k.geraet("g_deckel", 900) if deckel else None
        fest = [z for z in zutaten if z not in PULVER and z not in ("saft", "bbqsauce", "oel")]
        self.lagen = [k.streuung([z], 22, self.r * .90, 168 if z in FLEISCH else 70 if z == "knoblauch" else 140) for z in fest]
        for lage, z in zip(self.lagen, fest):
            for t in lage:
                t[0] = t[5] if gar and z in FLEISCH else t[0]
        self.alt = list(k.topf_lagen) if drin else []
        k.topf_lagen = [*self.alt, *self.lagen]
        self.glas = None
        if giessen:
            self.glas, self.farbe = k.geraet(giessen, 420), tuple(int(c) for c in bgr(FARBEN[giessen]))
            n = self.n = int(self.r * 2) + 6
            y, x = np.mgrid[0:n, 0:n].astype(np.float32) - n / 2
            self.weite = np.hypot(x, y) / self.r + .5 * (rauschen(k.rng, n, n, 60) - .5)
            m = runde_maske(n, self.r * .96, 8) * np.clip((rauschen(k.rng, n, n, 44) - .30) * 3.2, 0, 1)
            self.sosse = (m, np.array(self.farbe, np.float32) * (.75 + .6 * rauschen(k.rng, n, n, 26)[..., None]))
            k.topf_lagen.append(self)

    def guss(self, fr, p):
        m = (self.sosse[0] * np.clip((p * 1.5 - self.weite) / .12, 0, 1))[..., None] * .88
        kleb(fr, np.dstack([np.clip(self.sosse[1] * m, 0, 255), m * 255]).astype(np.uint8), CX, CY)

    def bild(self, q, d):
        k = self.k
        fr = kleb(k.grill.copy(), self.topf, CX, CY, 1, 0, schatten=44)
        for lage in self.alt:
            if isinstance(lage, Topf):
                lage.guss(fr, 1)
                continue
            for sp, x, y, w, *_ in lage:
                kleb(fr, sp, CX + x, CY + y, 1, w, schatten=10)
        ende = d * .42 if self.zeigt_uhr else d - (.85 if self.deckel is not None else .2)
        if self.glas is not None:
            ende = .15 + .45 * len(self.lagen)
        takt = ende / max(1, len(self.lagen))
        for j, lage in enumerate(self.lagen):
            for i, (sp, x, y, w, *_) in enumerate(lage):
                p = min(1, max(0, (q - j * takt - i * takt * .022) / .2))
                if p > 0:
                    kleb(fr, sp, CX + x, CY + y - (1 - p * p) * 800, 1.25 - .25 * p, w, schatten=10)
        if self.glas is not None:
            z = q - ende
            self.guss(fr, min(1, max(0, (z - .4) / (d - ende - .8))))
            kipp = sanft((z - .1) / .3) * (1 - sanft((q - d + .4) / .3))
            gx, gy = CX + 330, CY - 360 - 900 * (1 - weich(z / .3)) - 900 * sanft((q - d + .3) / .3)
            if .38 < z and q < d - .35:
                dick = int(24 * min(1, (z - .38) / .1, (d - .35 - q) / .1)) + 1
                pts = [(int(gx - 185 - 95 * v), int(gy + 40 + 280 * v * v)) for v in np.linspace(0, 1, 14)]
                cv2.polylines(fr, [np.array(pts, np.int32)], False, self.farbe, dick, cv2.LINE_AA)
            if z > 0:
                kleb(fr, self.glas, gx, gy, 1, 96 * kipp, schatten=26)
        if self.deckel is not None and q > ende:
            p = min(1, (q - ende) / .24)
            ruck = 5 * math.exp(-(q - ende - .24) * 12) * math.sin((q - ende) * 60) if p == 1 else 0
            kleb(fr, self.deckel, CX, CY + 24 - (1 - p * p) * 900 + ruck, 1.2 - .2 * p, 0, schatten=30)
        if self.zeigt_uhr and q > ende:
            Dampfgaren.uhr(fr, 900, 1490, int(92 * weich((q - ende) / .2)) + 1, sanft((q - ende) / (d - ende)))
        return k.feuer(fr, q, .8 if q < ende else 1.4)


class Einkochen(Ruehren):
    """Sosse im Topf: Sie blubbert, wird dunkler und dicker, der Loeffel ruehrt langsam."""

    def __init__(self, k, zutaten, farbe=None, pfanne=False, drin=(), basis=None, uhr=False):
        super().__init__(k, zutaten, farbe, topf=True, pfanne=pfanne, drin=drin, basis=basis)
        self.zeigt_uhr = uhr
        self.blasen = [(k.rng.uniform(0, 6.28), math.sqrt(k.rng.uniform(.02, .9)), k.rng.uniform(0, 1), k.rng.uniform(12, 34))
                       for _ in range(30)]
        self.hell = np.clip(self.fertig.astype(np.float32) * 1.12 + 8, 0, 255).astype(np.uint8)

    def bild(self, q, d):
        k = self.k
        fr = kleb(k.grill.copy(), self.gefaess, CX, self.cy + self.dy, 1, 0, schatten=44)
        p = sanft(q / (d - .2))
        winkel = q * 3.4
        t = mische(kreisel(self.tex, 7 * p + 2, winkel * .3), kreisel(self.hell, 0, winkel * .4), sanft(p / .4))
        t = mische(t, kreisel(self.fertig, 0, winkel * .4), sanft((p - .3) / .7))
        sp = np.dstack([t.astype(np.float32) * self.rand * self.maske[..., None], self.maske * 255]).astype(np.uint8)
        kleb(fr, sp, CX, self.cy)
        self.schwimmt(fr, q, winkel * .3)
        farbe = np.array(t[self.n // 2, self.n // 2], np.float32)
        for a, r, ph, gr in self.blasen:
            s = (q * 1.7 + ph) % 1
            x, y = int(CX + self.r * .9 * r * math.cos(a + winkel * .3)), int(self.cy + self.r * .9 * r * math.sin(a + winkel * .3))
            if s < .75:
                g = gr * s / .75
                cv2.circle(fr, (x, y), int(g), tuple(int(c) for c in farbe * .82), -1, cv2.LINE_AA)
                cv2.circle(fr, (x, y), int(g), tuple(int(min(255, c * 1.35 + 22)) for c in farbe), 2, cv2.LINE_AA)
                cv2.circle(fr, (int(x - g * .35), int(y - g * .35)), max(1, int(g * .18)), (226, 236, 246), -1, cv2.LINE_AA)
            else:
                cv2.circle(fr, (x, y), int(gr * (1 + (s - .75))), tuple(int(c) for c in farbe * .9), 2, cv2.LINE_AA)
        wx, wy = CX + self.r * .5 * math.cos(winkel), self.cy + self.r * .5 * math.sin(winkel)
        neig = -34 + 9 * math.cos(winkel)
        c, s = math.cos(math.radians(neig)), math.sin(math.radians(neig))
        lg = self.werkzeug.shape[0] / 2 - 70
        kleb(fr, self.werkzeug, wx - s * lg, wy - c * lg, 1, neig, schatten=30)
        if self.zeigt_uhr:  # Zeitraffer fuer stundenlanges Koecheln
            Dampfgaren.uhr(fr, 900, 1490, int(92 * weich(q / .2)) + 1, sanft(q / d))
        return k.feuer(fr, q, 1.5, .7)


class Wuerzen:
    """Gewuerz rieselt von oben und bleibt auf der Zutat liegen."""

    def __init__(self, k, zutaten, mit="rub", anzahl=1, groesse=None, korn=None):
        self.k = k
        gr = groesse or (820 if anzahl == 1 else 540)
        self.sp = k.geraet(zutaten[0], gr)
        self.orte = [(CX, CY)] if anzahl == 1 else [(CX, CY - 220), (CX, CY + 220)]
        g = k.bild(mit)
        ys, xs = np.nonzero(g[..., 3] > 250)
        m = (np.abs(ys - g.shape[0] * .3) < g.shape[0] * .16) if mit == "rub" else np.ones(len(ys), bool)
        ys, xs = ys[m], xs[m]
        r = k.rng
        n = 1500
        i = r.integers(0, len(ys), n)
        self.farbe = g[ys[i], xs[i], :3]
        if mit == "salz_pfeffer":
            self.farbe = np.where((r.random(n) < .5)[:, None], np.array([238, 240, 244], np.uint8), self.farbe)
        if korn:  # nur Salz bzw. nur Pfeffer
            hell, dunkel = ((222, 226, 232), (250, 251, 252)) if korn == "salz" else ((18, 22, 30), (52, 62, 78))
            self.farbe = r.integers(hell, dunkel, (n, 3)).astype(np.uint8)
        h, w = self.sp.shape[:2]
        self.x, self.y = r.uniform(0, w, n), r.uniform(0, h, n)
        self.gr = r.uniform(2.2, 5.5, n)
        self.zeit = np.sort(r.random(n))
        abstand = cv2.distanceTransform((self.sp[..., 3] < 128).astype(np.uint8), cv2.DIST_L2, 3)
        nah = abstand[np.minimum(self.y.astype(int), h - 1), np.minimum(self.x.astype(int), w - 1)]
        nah = r.random(n) < .6 * np.exp(-nah / 34) + (nah == 0)
        self.x, self.y, self.gr, self.zeit, self.farbe = (a[nah] for a in (self.x, self.y, self.gr, self.zeit, self.farbe))
        self.trifft = self.sp[np.minimum(self.y.astype(int), h - 1), np.minimum(self.x.astype(int), w - 1), 3] > 200

        k.ungewuerzt[zutaten[0]] = self.sp
        k.stand[zutaten[0]] = self.bestreut(1.0)
        k.krumen[zutaten[0]] = self.farbe

    def bestreut(self, lauf):
        sp = self.sp.copy()
        liegt = (self.zeit < lauf) & self.trifft
        for x, y, g, f in zip(self.x[liegt], self.y[liegt], self.gr[liegt], self.farbe[liegt]):
            cv2.circle(sp, (int(x * 8), int(y * 8)), int(g * 8), (int(f[0]), int(f[1]), int(f[2]), 255), -1, cv2.LINE_AA, 3)
        return sp

    def bild(self, q, d):
        fr = self.k.brett.copy()
        h, w = self.sp.shape[:2]
        lauf = (q - .1) / (d - .55)
        for ox, oy in self.orte:
            sp = self.bestreut(lauf)
            kleb(fr, sp, ox, oy, 1, 0, schatten=34)
            daneben = (self.zeit < lauf) & ~self.trifft
            for x, y, g, f in zip(self.x[daneben], self.y[daneben], self.gr[daneben], self.farbe[daneben]):
                cv2.circle(fr, (int((ox - w / 2 + x) * 8), int((oy - h / 2 + y) * 8)), int(g * 7),
                           (int(f[0]), int(f[1]), int(f[2])), -1, cv2.LINE_AA, 3)
            faellt = (self.zeit >= lauf) & (self.zeit < lauf + .16) & (lauf < 1)
            for x, y, g, f, z in zip(self.x[faellt], self.y[faellt], self.gr[faellt], self.farbe[faellt], self.zeit[faellt]):
                a = (z - lauf) / .16
                px, py = ox - w / 2 + x, oy - h / 2 + y - 900 * a
                cv2.line(fr, (int(px), int(py - 16)), (int(px), int(py)), (int(f[0]), int(f[1]), int(f[2])), int(g), cv2.LINE_AA)
        return fr


class Pinseln:
    """Der Pinsel streicht in Bahnen Glasur auf das Grillgut."""

    def __init__(self, k, zutaten, farbe=(120, 30, 10), anzahl=1, gar=True, groesse=None, grill=True, mit="g_pinsel", klar=False):
        """klar: Oel, das nur glaenzt und die Farbe der Zutat kaum aendert."""
        self.k = k
        self.grill = grill
        sp = k.geraet(zutaten[0], groesse or 820)
        if gar:
            sp = k.gegart(zutaten[0], groesse or 820, False)
        self.vor = sp
        al = self.vor[..., 3:].astype(np.float32) / 255
        f = self.vor[..., :3].astype(np.float32)
        g = f.mean(2, keepdims=True)
        glanz = np.clip(rauschen(k.rng, *sp.shape[:2], 22)[..., None] - .62, 0, 1) * 300
        if klar:
            f = f * .90 + bgr(farbe) * .10 * al + np.clip(glanz * .40, 0, 46) * al
        else:
            f = f * .56 + bgr(farbe) * (.12 + .42 * g / 255) * al + glanz * al * .3
        self.nach = np.dstack([np.clip(f, 0, 255), al * 255]).astype(np.uint8)
        k.stand[zutaten[0] + ("_gar" if gar else "")] = self.nach
        self.pinsel = k.geraet(mit, 760)
        h, w = sp.shape[:2]
        self.bahnen = 4
        self.spur = [(.5 + .52 * math.sin(i / 60 * self.bahnen * math.pi - math.pi / 2), i / 60) for i in range(61)]

    def bild(self, q, d):
        k = self.k
        fr = (k.grill if self.grill else k.brett).copy()
        h, w = self.vor.shape[:2]
        p = min(1, max(0, (q - .15) / (d - .5)))
        m = np.zeros((h, w), np.uint8)
        pts = [(int(x * w), int(y * h)) for x, y in self.spur[:int(p * 60) + 1]]
        if len(pts) > 1:
            cv2.polylines(m, [np.int32(pts)], False, 255, int(h / self.bahnen * 1.5), cv2.LINE_AA)
        m = cv2.GaussianBlur(m, (0, 0), 7)
        m3 = cv2.merge([m] * 4)
        sp = cv2.add(cv2.multiply(self.vor, 255 - m3, scale=1 / 255), cv2.multiply(self.nach, m3, scale=1 / 255))
        kleb(fr, sp, CX, CY, 1, 0, schatten=34)
        weg = weich((q - d + .35) / .3)
        x, y = self.spur[min(60, int(p * 60))]
        a = 26 + 10 * math.cos(p * self.bahnen * math.pi)
        c, s = math.cos(math.radians(-a)), math.sin(math.radians(-a))
        lg = self.pinsel.shape[0] / 2 - 30
        kleb(fr, self.pinsel, CX - w / 2 + x * w - s * lg + weg * 600, CY - h / 2 + y * h - c * lg - weg * 600, 1, -a, schatten=26)
        return k.feuer(fr, q, 1.0) if self.grill else fr


class Aufstecken:
    """Der Drehspiess faehrt durch ein ganzes Stueck Fleisch, zwei Klammern halten es fest."""

    def __init__(self, k, zutaten, groesse=800):
        self.k = k
        self.sp = k.geraet(zutaten[0], groesse)
        self.y = CY + int(self.sp.shape[0] * .02)
        self.links = CX - self.sp.shape[1] // 2

    def stange(self, fr, x1, schatten=True):
        y, r = self.y, 13
        x1 = int(min(W, x1))
        if x1 <= 0:
            return
        if schatten:
            cv2.line(fr, (0, y + 40), (x1, y + 40), (14, 18, 26), 16, cv2.LINE_AA)
        licht = np.cos((np.arange(-r, r + 1) + 4) / r * 1.45)[:, None, None]
        fr[y - r:y + r + 1, :x1] = np.clip(np.array([150, 152, 156]) * (.25 + .85 * np.clip(licht, 0, 1)), 0, 255)
        if x1 < W:
            cv2.fillPoly(fr, [np.array([[x1, y - r], [x1 + 46, y], [x1, y + r]], np.int32)], (128, 130, 134), cv2.LINE_AA)

    def klammer(self, fr, x, seite):
        """Gabel mit zwei Zinken, die ins Fleisch greifen. seite: 1 = Zinken nach rechts."""
        y = self.y
        for dy in (-62, 62):
            for dick, f in ((15, (70, 72, 78)), (8, (168, 170, 176))):
                cv2.polylines(fr, [np.array([[x, y], [x, y + dy], [x + seite * 105, y + dy]], np.int32)], False, f, dick, cv2.LINE_AA)
        cv2.rectangle(fr, (x - 24, y - 26), (x + 24, y + 26), (74, 76, 82), -1, cv2.LINE_AA)
        cv2.rectangle(fr, (x - 24, y - 26), (x + 24, y - 12), (150, 152, 158), -1, cv2.LINE_AA)

    def zusammen(self, fr, sp, x1=W, griff=1.0):
        self.stange(fr, x1)
        b = self.sp.shape[1]
        if griff > 0:
            self.klammer(fr, int(self.links - 42 - 420 * (1 - griff)), 1)
            self.klammer(fr, int(self.links + b * .93 + 62 + 420 * (1 - griff)), -1)
        return kleb(fr, sp, CX, CY, 1, 0, schatten=30)

    def bild(self, q, d):
        fr = self.k.brett.copy()
        rein = sanft((q - .15) / (d * .5))
        return self.zusammen(fr, self.sp, -60 + (W + 160) * rein, sanft((q - d * .58) / .4))


class Drehspiess(Aufstecken):
    """Das aufgesteckte Fleisch dreht sich ueber der Hitze und wird rundum goldbraun; Fett tropft herunter."""

    def __init__(self, k, zutaten, groesse=800, runden=2.5):
        super().__init__(k, zutaten, groesse)
        self.runden = runden
        h, w = self.sp.shape[:2]
        blank = k.ungewuerzt.get(zutaten[0], self.sp)
        blank = cv2.resize(blank, (w, h), interpolation=cv2.INTER_AREA)
        al = self.sp[..., 3].astype(np.float32) / 255
        f = blank[..., :3].astype(np.float32)
        voll = (al > .9).astype(np.float32)[..., None]  # Farbe auch unter den Luecken, damit die Haut rundum reicht
        fuell = cv2.GaussianBlur(f * voll, (0, 0), 26) / np.maximum(cv2.GaussianBlur(voll[..., 0], (0, 0), 26)[..., None], 1e-3)
        f = f * voll + fuell * (1 - voll)
        g = np.clip((f.mean(2, keepdims=True) / 255 - .22) / .62, 0, 1)
        n = (rauschen(k.rng, h, w, 90) * .6 + rauschen(k.rng, h, w, 24) * .4)[..., None]
        braun = np.array([6, 18, 66], np.float32) * (1 - g) + np.array([34, 98, 212], np.float32) * g
        braun = braun * (.62 + .62 * n)
        self.roh, self.braun = f, np.clip(braun, 0, 255)
        self.al = al
        unten, oben = np.full(w, h / 2, np.float32), np.full(w, h / 2 - 1, np.float32)
        for x in range(w):
            ys = np.nonzero(al[:, x] > .3)[0]
            if len(ys):
                oben[x], unten[x] = ys[0], ys[-1] + 1
        oben, unten = (cv2.GaussianBlur(a[None], (0, 0), 9)[0] for a in (oben, unten))
        self.mitte, self.halb = (oben + unten) / 2, np.maximum(8, (unten - oben) / 2)
        y = np.arange(h, dtype=np.float32)[:, None]
        v = np.clip((y - self.mitte) / self.halb, -1, 1)
        self.winkel = np.arcsin(v)
        self.licht = (.62 + .52 * np.cos(self.winkel + .55))[..., None]
        self.xs = np.repeat(np.arange(w, dtype=np.float32)[None], h, 0)
        r = k.rng
        farben = k.krumen.get(zutaten[0])
        self.krumen = [] if farben is None else [
            (x, a, g, farben[i].astype(np.float32)) for x, a, g, i in
            zip(r.uniform(4, w - 4, 2600), r.uniform(0, 2 * math.pi, 2600), r.uniform(2.2, 5, 2600), r.integers(0, len(farben), 2600))]
        self.tropfen = [(k.rng.uniform(.18, .78), k.rng.uniform(0, 1)) for _ in range(7)]

    def gedreht(self, phi, p):
        f = self.roh * (1 - p) + self.braun * p
        ys = (self.mitte + self.halb * .97 * np.sin(self.winkel + phi)).astype(np.float32)
        f = cv2.remap(f, self.xs, ys, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        glanz = np.clip(np.cos(self.winkel + .75), 0, 1)[..., None] ** 14 * 46 * p
        f = np.clip(f * self.licht + glanz, 0, 255) * self.al[..., None]
        f = np.ascontiguousarray(f)
        for x, a, g, farbe in self.krumen:  # Gewuerz laeuft mit der Haut mit und wird dunkler
            c = math.cos(a - phi)
            if c > .12:
                i = int(x)
                y = self.mitte[i] + self.halb[i] * .97 * math.sin(a - phi)
                if self.al[min(len(self.al) - 1, max(0, int(y))), i] > .9:
                    hell = (.45 + .55 * c) * (1 - .45 * p)
                    cv2.ellipse(f, (int(x * 8), int(y * 8)), (int(g * 8), max(8, int(g * 8 * c))), 0, 0, 360,
                                tuple(float(v * hell) for v in farbe), -1, cv2.LINE_AA, 3)
        return np.dstack([f, self.al * 255]).astype(np.uint8)

    def bild(self, q, d):
        fr = self.k.grill.copy()
        p = sanft(q / (d * .82))
        phi = 2 * math.pi * self.runden * q / d
        h, w = self.sp.shape[:2]
        for x, ph in self.tropfen:
            z = (q * .8 + ph) % 1
            if p > .25 and z < .7:
                i = int(x * w)
                y = CY - h / 2 + self.mitte[i] + self.halb[i] + 620 * (z / .7) ** 2
                cv2.ellipse(fr, (int(self.links + i), int(y)), (5, 10), 0, 0, 360, (70, 150, 214), -1, cv2.LINE_AA)
        sp = self.gedreht(phi, p)
        self.stange(fr, W, False)
        self.klammer(fr, int(self.links - 42), 1)
        self.klammer(fr, int(self.links + w * .93 + 62), -1)
        kleb(fr, sp, CX, CY + 7 * math.sin(phi), 1, 0, gy=1 + .035 * math.sin(2 * phi), schatten=26)
        return self.k.feuer(fr, q, 1.2)


class Wickeln:
    """Rolle wird gedreht und dabei von links nach rechts eingewickelt (Bacon oder Teig)."""

    def __init__(self, k, zutaten, huelle="bacon", rund=False):
        self.k = k
        self.rund = rund
        self.b, self.h = (520, 520) if rund else (860, 300)
        kern = k.bild(zutaten[0])
        fest = kern[..., 3] > 250
        ys, xs = np.nonzero(fest)
        y0, x0 = int(np.median(ys)), int(np.median(xs))
        s = 40
        while s < min(kern.shape[:2]) // 2 - 4 and fest[max(0, y0 - s):y0 + s, max(0, x0 - s):x0 + s].mean() > .985:
            s += 6
        t = kern[max(0, y0 - s):y0 + s, max(0, x0 - s):x0 + s, :3]
        t = cv2.resize(t, (300, 300), interpolation=cv2.INTER_CUBIC)
        if zutaten[0] in ("bratwurst", "fleischwurst"):
            t = cv2.GaussianBlur(t, (0, 0), 60)
        dunkel = cv2.dilate((t.max(2) < 92).astype(np.uint8), np.ones((7, 7), np.uint8))
        t = cv2.inpaint(t.copy(), dunkel, 9, cv2.INPAINT_TELEA)
        self.kern = np.tile(np.vstack([np.hstack([t, t[:, ::-1]]), np.hstack([t[::-1], t[::-1, ::-1]])]), (2, 3, 1))[:1200]
        h = k.bild(huelle)
        self.streif = 118
        if huelle == "bacon":
            # ein einzelner Streifen aus dem Bild
            zeile = h[h.shape[0] // 2, :, 3] > 250
            enden = np.flatnonzero(np.diff(zeile.astype(int)))
            a, e = enden[0] + 8, enden[1] - 6
            st = h[int(h.shape[0] * .12):int(h.shape[0] * .88), a:e, :3]
        else:
            st = h[int(h.shape[0] * .42):int(h.shape[0] * .85), int(h.shape[1] * .2):int(h.shape[1] * .8), :3]
        st = cv2.resize(st, (self.streif, 900), interpolation=cv2.INTER_CUBIC)
        kante = np.clip(np.minimum(np.arange(self.streif), self.streif - 1 - np.arange(self.streif)) / 9, .45, 1)
        self.st = np.clip(st * kante[None, :, None], 0, 255).astype(np.uint8)
        self.st = np.vstack([self.st, self.st[::-1]])

    def bild(self, q, d):
        fr = self.k.brett.copy()
        b, h = self.b, self.h
        p = sanft((q - .15) / (d - .5))
        roll = q * 420
        yy, xx = np.mgrid[0:h, 0:b].astype(np.float32)
        v = (yy - h / 2) / (h / 2)
        if self.rund:
            u = (xx - b / 2) / (b / 2)
            hoch = np.sqrt(np.clip(1 - u * u, 0, 1))
            v = v / np.maximum(hoch, .02)
            al = np.clip((1 - np.hypot(u, (yy - h / 2) / (h / 2))) * b / 6, 0, 1)
        else:
            e = 40
            dx = np.clip(np.maximum(e - xx, xx - (b - 1 - e)), 0, None) / e
            al = np.clip((1 - np.sqrt(np.clip(dx ** 2 + v ** 2, 0, 4))) * h / 5 + .5, 0, 1) if False else \
                np.clip((1 - dx ** 2 - np.clip(np.abs(v) - .0, 0, 1) ** 8) * 22, 0, 1)
        w = np.arcsin(np.clip(v, -.999, .999)) * h / 2  # Abwicklung des Zylinders
        kern = cv2.remap(self.kern, xx % 1700, (w + roll + 600) % 1190, cv2.INTER_LINEAR).astype(np.float32)
        schraeg = xx + (w + roll % 100000) * .0 + w * .42
        sx = schraeg % self.streif
        huelle = cv2.remap(self.st, sx.astype(np.float32), ((w + roll + np.floor(schraeg / self.streif) * 260) % 1790).astype(np.float32),
                           cv2.INTER_LINEAR).astype(np.float32)
        grenze = -80 + p * (b + 200)
        m = np.clip((grenze - (xx + w * .42)) / 3 + .5, 0, 1)[..., None]
        schatten = 1 - .5 * np.exp(-np.clip((xx + w * .42) - grenze, 0, 400) / 14)[..., None] * (1 - m)
        f = kern * schatten * (1 - m) + huelle * m
        licht = (.46 + .62 * np.sqrt(np.clip(1 - (v * .96 + .25) ** 2, 0, 1)))[..., None]
        f = np.clip(f * licht, 0, 255) * al[..., None]
        sp = np.dstack([f, al * 255]).astype(np.uint8)
        kleb(fr, sp, CX, CY, 1, 0, schatten=40)
        if .02 < p < .97:  # loses Ende des Streifens
            x = CX - b / 2 + grenze - 40
            if CX - b / 2 < x < CX + b / 2:
                st = np.dstack([self.st[:420], np.full((420, self.streif), 255, np.uint8)])
                y = CY + (h / 2) * (1 if not self.rund else math.sqrt(max(0, 1 - ((x - CX) / (b / 2)) ** 2)))
                kleb(fr, st, x - 26, y + 175, 1, -8 + 5 * math.sin(q * 9), gy=.98, schatten=18)
        return fr


class Zupfen:
    """Das gegarte Stueck wird auseinandergezogen, darunter waechst der Berg aus Fasern."""

    def __init__(self, k, zutaten, zu="pulled_pork"):
        self.k = k
        ganz = k.gegart(zutaten[0], 800, False)
        m = ganz.shape[1] // 2
        self.haelften = [ganz[:, :m], ganz[:, m:]]
        self.berg = k.geraet(zu, 860)
        fest = np.argwhere(self.berg[..., 3] > 250)
        self.fasern = []
        for i in range(46):
            yy, xx = fest[k.rng.integers(len(fest))]
            n = 120
            t = self.berg[max(0, yy - 26):yy + 26, max(0, xx - n // 2):xx + n // 2].copy()
            hh, ww = t.shape[:2]
            v, u = np.mgrid[0:hh, 0:ww].astype(np.float32)
            a = np.clip((1 - ((u - ww / 2) / (ww / 2)) ** 2 - ((v - hh / 2) / (hh / 4)) ** 2) * 3, 0, 1)[..., None]
            self.fasern.append(((t * a).astype(np.uint8), k.rng.uniform(0, 6.28), k.rng.uniform(260, 560), k.rng.uniform(0, 360)))

    def bild(self, q, d):
        fr = self.k.brett.copy()
        p = sanft((q - .35) / (d - 1.0))
        if p > 0:
            kleb(fr, self.berg, CX, CY + 10, .35 + .65 * p, 0, schatten=34)
        wackel = 3 * math.sin(q * 26) * (1 - p)
        weg = 1 - sanft((p - .45) / .4)
        for i, sp in enumerate(self.haelften):
            r = -1 if i == 0 else 1
            kleb(fr, sp, CX + r * (sp.shape[1] / 2 + 330 * p), CY - 30 * p, 1 - .25 * p, wackel - r * 14 * p, schatten=30, deck=weg)
        for i, (sp, w, weit, dr) in enumerate(self.fasern):
            z = (q - .4 - i * .02) / .45
            if 0 < z < 1:
                kleb(fr, sp, CX + math.cos(w) * weit * z, CY + math.sin(w) * weit * .7 * z - 220 * z * (1 - z) * 2, 1.3, dr + 200 * z,
                     schatten=8, deck=min(1, (1 - z) * 3))
        return fr


class Einritzen:
    """Das Messer ritzt ein Rautenmuster (Fettdeckel, Kaese) oder schneidet der Laenge nach ein."""

    def __init__(self, k, zutaten, laengs=False, groesse=820, farbe=(150, 60, 52), feld=(.16, .84)):
        self.k = k
        self.sp = k.geraet(zutaten[0], groesse)
        h, w = self.sp.shape[:2]
        a, b = feld
        self.linien = []
        if laengs:
            n = laengs if isinstance(laengs, int) and laengs is not True else 4
            self.linien = [((w * (i + .5) / n, h * a), (w * (i + .5) / n, h * b)) for i in range(n)]
        else:
            for s1 in (1, -1):
                for i in range(6):
                    x = w * (a + (b - a) * (i + .5) / 6)
                    self.linien.append(((x - s1 * h * .22, h * a), (x + s1 * h * .22, h * b)))
        self.farbe = farbe
        self.messer = k.geraet("g_messer", 780)
        k.stand[zutaten[0]] = self.lage(len(self.linien))

    def lage(self, n):
        h, w = self.sp.shape[:2]
        m, licht = np.zeros((h, w), np.uint8), np.zeros((h, w), np.uint8)
        for i, ((x0, y0), (x1, y1)) in enumerate(self.linien):
            p = min(1, n - i)
            if p <= 0:
                break
            ende = (int(x0 + (x1 - x0) * p), int(y0 + (y1 - y0) * p))
            cv2.line(m, (int(x0), int(y0)), ende, 255, 6, cv2.LINE_AA)
            cv2.line(licht, (int(x0) + 5, int(y0)), (ende[0] + 5, ende[1]), 255, 3, cv2.LINE_AA)
        fest = cv2.erode((self.sp[..., 3] > 240).astype(np.uint8), np.ones((15, 15), np.uint8))
        m, licht = ((cv2.GaussianBlur(x, (0, 0), 1.3) * fest)[..., None].astype(np.float32) / 255 for x in (m, licht))
        f = self.sp[..., :3] * (1 - .75 * m) + bgr(self.farbe) * .75 * m
        return np.dstack([np.clip(f + 46 * licht * (1 - m), 0, 255), self.sp[..., 3]]).astype(np.uint8)

    def bild(self, q, d):
        n = len(self.linien) * min(1, max(0, (q - .2) / (d - .65)))
        fr = kleb(self.k.brett.copy(), self.lage(n), CX, CY, 1, 0, schatten=34)
        h, w = self.sp.shape[:2]
        i = min(len(self.linien) - 1, int(n))
        (x0, y0), (x1, y1) = self.linien[i]
        p = min(1, n - i)
        x, y = CX - w / 2 + x0 + (x1 - x0) * p, CY - h / 2 + y0 + (y1 - y0) * p
        weg = sanft((q - d + .4) / .35) + 1 - weich(q / .2)
        mh, mw = self.messer.shape[:2]
        if mh > mw:
            return kleb(fr, self.messer, x + 150 + 600 * weg, y - mh * .42 - 300 * weg, 1, -22, schatten=24)
        return kleb(fr, self.messer, x + mw * .42 + 700 * weg, y - 130 - 300 * weg, 1, 18, schatten=24)


class Einoelen:
    """Ein Pinsel streicht Oel auf den leeren Rost oder auf ein Brett."""

    def __init__(self, k, zutaten=(), brett=False):
        self.k = k
        self.grund = k.brett if brett else k.grill
        self.brett = brett
        self.pinsel = k.geraet("g_pinsel", 760)
        hell = np.clip(self.grund.astype(np.float32) * 1.30 + np.array([6, 20, 30], np.float32), 0, 255)
        glanz = np.clip(rauschen(k.rng, H, W, 26)[..., None] - .66, 0, 1) * np.array([150, 220, 250], np.float32) * (.12 if brett else 1)
        dunkel = (self.grund.max(2, keepdims=True) > 24) if not brett else 1
        self.nass = np.clip(hell + glanz * dunkel, 0, 255).astype(np.uint8)
        self.spur = [(CX + 330 * math.sin(i / 60 * 5 * math.pi - math.pi / 2), 720 + 860 * i / 60) for i in range(61)]

    def bild(self, q, d):
        p = min(1, max(0, (q - .15) / (d - .5)))
        m = np.zeros((H // 4, W // 4), np.uint8)
        pts = np.array(self.spur[:int(p * 60) + 1]) / 4
        cv2.polylines(m, [np.int32(pts)], False, 255, 52, cv2.LINE_AA)
        m = cv2.merge([cv2.resize(cv2.GaussianBlur(m, (0, 0), 5), (W, H))] * 3)
        fr = cv2.add(cv2.multiply(self.grund, 255 - m, scale=1 / 255), cv2.multiply(self.nass, m, scale=1 / 255))
        x, y = self.spur[int(p * 60)]
        weg = weich((q - d + .35) / .3)
        kleb(fr, self.pinsel, x + 190 + 600 * weg, y - 300 - 600 * weg, 1, -30, schatten=26)
        return fr if self.brett else self.k.feuer(fr, q, .7)


class Ruhen:
    """Fleisch liegt ruhig auf dem Brett, eine Uhr laeuft (ziehen lassen, ruhen lassen)."""

    def __init__(self, k, zutaten, gar=True, groesse=820):
        self.k, self.gar = k, gar
        self.sp = k.gegart(zutaten[0], groesse, False) if gar else k.geraet(zutaten[0], groesse)

    def bild(self, q, d):
        fr = kleb(self.k.brett.copy(), self.sp, CX, CY - 40, 1, 0, schatten=34)
        Dampfgaren.uhr(fr, CX, 1560, int(110 * weich(q / .2)) + 1, sanft(q / d))
        return self.k.reel.dampf(fr, q, .7) if self.gar else fr


class SpiessTraeufeln(SpiessGrill):
    """Die fertigen Spiesse bekommen frischen Saft."""

    def __init__(self, k, zutaten, frucht="limette", **opt):
        super().__init__(k, zutaten, **opt)
        self.frucht = k.stueck(frucht, 300)[0] if k.bild("s_" + frucht) is not None else k.geraet(frucht, 300)
        self.saft = tuple(int(c) for c in bgr(FARBEN[frucht]))

    def bild(self, q, d):
        fr = self.k.grill.copy()
        for j in range(self.m):
            y = self.reihe(j) * .94 + CY * .06
            kleb(fr, self.stab, CX, y, 1, 0, schatten=16)
            for i in range(self.n):
                kleb(fr, self.gar[j][i], 220 + i * self.gr * .86, y, 1, 0, schatten=12)
        weg = 1 - weich(q / .3) + sanft((q - d + .4) / .35)
        x = CX + 260 * math.sin(q * 2.4 - .8)
        for i in range(26):
            z = (q - .35 - i * (d - 1.1) / 26) / .45
            if 0 < z < 1:
                tx = CX + 260 * math.sin((q - z * .45) * 2.4 - .8) + 46 * math.sin(i * 2.7)
                cv2.ellipse(fr, (int(tx), int(700 + (160 + (i * 167) % 760) * z * z)), (6, 12), 0, 0, 360, self.saft, -1, cv2.LINE_AA)
        kleb(fr, self.frucht, x, 600 - 700 * weg, 1 + .05 * math.sin(q * 20), 20 * math.sin(q * 3), schatten=26)
        return self.k.feuer(fr, q)


SZENEN = {"puerieren": Puerieren, "ruehren": Ruehren, "mengen": Mengen, "schneiden": Schneiden, "spiess": Spiess,
          "spiess_grill": SpiessGrill, "wenden": Wenden, "garen": Garen, "pfanne": Pfanne, "topf": Topf,
          "einkochen": Einkochen, "wuerzen": Wuerzen, "pinseln": Pinseln, "wickeln": Wickeln, "zupfen": Zupfen,
          "formen": Formen, "dampfgaren": Dampfgaren, "beilagen": Beilagen, "abtropfen": Abtropfen, "halbieren": Halbieren,
          "betraeufeln": Betraeufeln, "platte": Platte, "belegen": Belegen, "aufstecken": Aufstecken,
          "drehspiess": Drehspiess, "einritzen": Einritzen, "einoelen": Einoelen, "ruhen": Ruhen,
          "spiess_traeufeln": SpiessTraeufeln}

# Angaben fuers Reel statt fuer die Szene: Dauer im Rezept, Laenge im Reel, Kerntemperatur/Garprobe hier zeigen, Starttemperatur
ANGABEN = {"zeit", "sek", "probe", "von"}
HEISS = {"platte", "drehspiess", "garen", "dampfgaren", "wenden", "spiess_grill", "pfanne", "topf"}

# Neue Rezepte ohne eigenen Eintrag: Szene nach der Ueberschrift des Schritts
REGELN = [("pürier|mixen", "puerieren", "Pürieren"), ("wickel|einroll", "wickeln", "Einwickeln"),
          ("spieß", "spiess", "Aufspießen"), ("schicht|dutch oven|schmor", "topf", "In den Topf"),
          ("pull|zupf", "zupfen", "Zerzupfen"), ("einkoch|köchel|reduz|ablösch", "einkochen", "Einkochen"),
          ("anbrat|andünst|pfanne|plancha|anschwitz", "pfanne", "Anbraten"),
          ("glasier|bestreich", "pinseln", "Glasieren"), ("vermeng|unterheb|untermeng", "mengen", "Vermengen"),
          ("rühr|dressing|emulg|sauce|soße|teig|dip", "ruehren", "Verrühren"),
          ("würz|marinier|einreib|rub", "wuerzen", "Würzen"), ("schneid|würfel|hobel", "schneiden", "Schneiden"),
          ("räucher|garen|schmoren|backen|ruhen", "garen", "Garen"), ("grill|wenden", "wenden", "Grillen")]


def automatisch(rezept, zutaten):
    """Zwei bis drei passende Szenen fuer ein Rezept. zutaten: Bildnamen aus den Reel-Texten."""
    fest = [z for z in zutaten if z not in PULVER and z not in FARBEN]
    fleisch = [z for z in fest if z in FLEISCH]
    haupt = (fleisch or fest)[:1]
    creme = [z for z in zutaten if z in FARBEN]
    topf = "dutch" in rezept["methoden"]
    braucht = {"puerieren": zutaten if fest else None, "wickeln": haupt if haupt != ["bacon"] and "bacon" in zutaten else None,
               "spiess": fest, "topf": fest if topf else None, "zupfen": fleisch[:1], "einkochen": creme, "pfanne": fest,
               "pinseln": fleisch[:1], "mengen": fest if len(fest) > 1 else None, "ruehren": creme,
               "wuerzen": haupt, "schneiden": haupt, "garen": haupt, "wenden": haupt}
    szenen = []
    for s in rezept["varianten"][0]["schritte"]:
        for muster, art, wort in REGELN:
            if re.search(muster, s["titel"].lower()) and braucht[art] and art not in [x[0] for x in szenen]:
                szenen.append([art, wort, list(braucht[art])])
                break
    if topf and fest and "topf" not in [x[0] for x in szenen]:
        szenen.append(["topf", "In den Topf", fest])
    if "zupfen" in [x[0] for x in szenen] and fleisch[0].startswith("haehnchen"):
        next(x for x in szenen if x[0] == "zupfen").append({"zu": "pulled_chicken"})
    if len(szenen) > 4:  # langes Garen nie weglassen
        mitte = sorted(range(1, len(szenen) - 1), key=lambda i: szenen[i][0] not in HEISS)[:2]
        szenen = [szenen[i] for i in [0, *sorted(mitte), len(szenen) - 1]]
    arten = [x[0] for x in szenen]
    if "pfanne" in arten:  # nahtlos weiter: gleiche Pfanne, Angebratenes bleibt sichtbar und braun
        for x in szenen[arten.index("pfanne") + 1:]:
            if x[0] == "einkochen":
                x.append({"pfanne": True, "drin": fest[:2]})
            elif x[0] == "topf":
                x.append({"gar": True})
    if not szenen:
        art, wort = ("ruehren", "Verrühren") if creme and not fest else ("mengen", "Vermengen") \
            if rezept["methoden"] == ["ohne"] else ("wenden", "Grillen")
        szenen = [[art, wort, (creme if art == "ruehren" else fest) or list(zutaten)]]
    return szenen


def opt(eintrag):
    return eintrag[3] if len(eintrag) > 3 else {}


def baue(reel, eintraege, lade):
    """[(Beschriftung, Szene)] fuer die Eintraege aus reels.json oder automatisch()."""
    k = Kueche(reel, lade)
    szenen = []
    for e in eintraege:
        k.dauer = opt(e).get("sek", getattr(reel, "lang", 2.0))
        szenen.append((e[1], SZENEN[e[0]](k, list(e[2]), **{a: b for a, b in opt(e).items() if a not in ANGABEN})))
    return szenen
