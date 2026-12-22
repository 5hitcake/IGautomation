"""Baut den Wischbeitrag (4:5, 1080x1350): Seite 1 = Rezeptname mit Zutaten, danach Schritte, Merkkarte
und Community-Aufruf. Gerendert mit dem vorinstallierten Chrome. mit_musik() macht aus jeder Seite ein
kurzes Video mit Musik, weil die Instagram-Schnittstelle Musik bei Wischbeitraegen nicht annimmt.

  python grillbibel_beitrag.py --rezept pulled-pork --ordner /tmp/test   (nur die Bilder)
"""
import argparse
import base64
import html
import os
import re
import shutil
import subprocess
import tempfile

import grillbibel_daten as gd
import grillbibel_ton as ton
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

CHROME = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]
MAX_SEITEN = 10  # Grenze der Instagram-Schnittstelle
MUSIK_DAUER = 16  # Sekunden je Seite, danach beginnt das Video von vorn (8 Takte bei 120 BPM)

STIL = """
@font-face{font-family:B;src:url(%(bebas)s)}@font-face{font-family:P;src:url(%(mono)s)}
@font-face{font-family:S;src:url(%(serif)s)}
*{box-sizing:border-box;margin:0}html,body{width:1080px;height:1350px;overflow:hidden}
body{position:relative;color:#fff0d6;font:44px/1.36 S;background:#1c140d}
.bg{position:absolute;inset:0;width:100%%;height:100%%;object-fit:cover}.g{position:absolute;inset:0}
.t{position:absolute;left:80px;right:80px}h2{font:400 128px/.95 B}.k{font:34px/1.3 P;color:#ff8a5c}
.foot{position:absolute;left:80px;right:80px;bottom:52px;display:flex;justify-content:space-between;
font:30px P;color:#f1e4d0}
.hell{color:#2b1d10}.hell .k{color:#a83808}.hell .foot{color:#5f4d39}
ul{list-style:none;padding:0}li{padding:.38em 0;border-bottom:2px solid #b8925a}li:last-child{border:0}
h3{font:400 1.5em/1.05 B;margin:.75em 0 .12em}h3:first-child{margin-top:0}h3 b{color:#ff8a5c;font-weight:400;
margin-right:.3em}
.row{display:grid;grid-template-columns:1fr 1fr;gap:44px 50px}.row p:first-child{font:30px P;color:#5f4d39}
.row p:last-child{font:400 84px/1 B}
"""
PASSEND = """<script>document.fonts.ready.then(()=>{const e=document.querySelector('.fit');if(!e)return;
let s=+e.dataset.max;const h=+e.dataset.h;e.style.fontSize=s+'px';
while(e.scrollHeight>h&&s>24){s--;e.style.fontSize=s+'px'}})</script>"""


def e(s):
    return html.escape(s)


def datei(pfad):
    return "file://" + os.path.abspath(pfad)


def kurz_text(t, grenze):
    """Kuerzt nur an Satzgrenzen; gekuerzte Schritte verweisen auf das ganze Rezept."""
    if len(t) <= grenze:
        return t
    saetze = re.split(r"(?<=[a-zäöüß)]{2}[.!?])\s+(?=[A-ZÄÖÜ])", t)
    aus = saetze[0]
    for s in saetze[1:]:
        if len(aus) + len(s) + 1 > grenze:
            break
        aus += " " + s
    return aus


def gruppen(schritte, plaetze):
    """Schritte in hoechstens 'plaetze' moeglichst gleich lange Gruppen teilen (Reihenfolge bleibt)."""
    laenge = [len(s["text"]) + 90 for s in schritte]
    for n in range(1, plaetze + 1):
        grenze = max(max(laenge), sum(laenge) / n * 1.18)
        if n < plaetze and grenze > 640:
            continue
        aus, summe = [[]], 0
        for i, (s, lg) in enumerate(zip(schritte, laenge, strict=True), 1):
            if aus[-1] and summe + lg > grenze and len(aus) < plaetze:
                aus.append([])
                summe = 0
            aus[-1].append((i, s))
            summe += lg
        return aus
    return [list(enumerate(schritte, 1))]


def titel_mass(name):
    """Schriftgroesse und Zeilen fuer den Rezeptnamen auf Seite 1 (Bebas Neue, 920 px breit)."""
    einzeilig = 920 / (.42 * len(name))
    if einzeilig >= 92:
        return min(150, int(einzeilig)), 1
    return min(108, int(920 / (.42 * max(len(name) * .62, max(map(len, re.split("[ -]", name))))))), 2


def seiten(rezept, variante, foto):
    """HTML-Koerper aller Seiten."""
    r, v = rezept, variante
    hell = (f'<img class=bg src="{datei(os.path.join(gd.ASSETS, "hintergrund", "holz_natur.jpg"))}">'
            '<div class=g style="background:#fff8ecb8"></div>')
    mehrere = len(r["varianten"]) > 1
    methode = gd.METHODEN.get(v["methode"], "") if mehrere else ""
    aus = []

    zutaten = v["zutaten"]
    teile = [zutaten] if len(zutaten) <= 10 else [zutaten[:(len(zutaten) + 1) // 2], zutaten[(len(zutaten) + 1) // 2:]]
    menge = re.sub(r"^Zutaten\s*(—\s*)?", "", v["zutaten_titel"])
    dazu = "".join(f"<h3>{e(d['titel'])}</h3><p>{e(kurz_text(d['text'], 520))}</p>" for d in v.get("dazu", []))
    klein = bool(dazu) and len(zutaten) <= 5 and len(dazu) < 1100  # passt noch mit auf die Zutatenseite
    for i, teil in enumerate(teile):
        li = "".join(f"<li>{e(kurz_text(z, 260))}</li>" for z in teil)
        unter = " · ".join(x for x in (menge, methode) if x) or "Alles, was du brauchst"
        groesse, zeilen = (128, 1) if i else titel_mass(r["name"])
        kopf = "Zutaten 2" if i else r["name"]
        if not i:
            unter = " · ".join(x for x in ("Zutaten", menge, methode) if x)
        oben = 290 if zeilen == 1 else 130 + int(groesse * 1.9)
        aus.append(("hell", f'{hell}<div class=t style="top:72px"><h2 style="font-size:{groesse}px;text-wrap:balance">'
                            f'{e(kopf)}</h2><p class=k style="margin-top:8px">{e(unter)}</p></div>'
                            f'<div class="t fit" data-max=46 data-h={1200 - oben} '
                            f'style="top:{oben}px;height:{1200 - oben}px"><ul>{li}</ul>{'<div style="height:.7em"></div>' + dazu if klein else ""}</div>'))
    if dazu and not klein:
        aus.append(("hell", f'{hell}<div class=t style="top:72px"><h2>Dazu</h2><p class=k>Gewürz, Marinade und Soße</p></div>'
                            f'<div class="t fit" data-max=44 data-h=930 style="top:270px;height:930px">{dazu}</div>'))

    plaetze = MAX_SEITEN - len(aus) - 2
    bloecke = gruppen(v["schritte"], min(5, plaetze))
    for n, block in enumerate(bloecke):
        lage = [20, 80, 50, 35, 65][n % 5]
        innen = "".join(f"<h3><b>{i}</b>{e(s['titel'])}</h3><p>{e(kurz_text(s['text'], 700))}</p>" for i, s in block)
        aus.append(("", f'<img class=bg src="{foto}" style="height:560px;object-position:{lage}% {lage}%;'
                        f'transform:scale({1.05 + .12 * (n % 3):.2f});transform-origin:{lage}% 60%">'
                        '<div class=g style="background:linear-gradient(#120a0430 0,#120a0455 20%,#120a04 41%)"></div>'
                        f'<div class="t fit" data-max=42 data-h=790 style="top:440px;height:790px">{innen}</div>'))

    werte = "".join(f"<div><p>{e(a)}</p><p>{e(re.sub(r'\s*\(.*?\)', '', b))}</p></div>" for a, b in v["werte"].items())
    tipp = (f'<p style="margin-top:60px;padding-top:36px;border-top:2px solid #d3bd94"><span class=k '
            f'style="display:block;margin-bottom:10px">Gut zu wissen</span>{e(kurz_text(v["tipp"], 420))}</p>'
            if v["tipp"] else "")
    weitere = ""
    if mehrere:
        namen = [gd.METHODEN[x["methode"]] for x in r["varianten"] if x is not v and x["methode"] in gd.METHODEN]
        andere = " und ".join(filter(None, [", ".join(namen[:-1]), *namen[-1:]])) or "weitere Zubereitungen"
        weitere = f'<p class=k style="margin-top:40px">Auch für {e(andere)}: Link in der Bio</p>'
    aus.append(("hell", f'{hell}<div class=t style="top:72px"><h2>Speicher dir das</h2><p class=k>{e(r["name"])}'
                        f'{" · " + e(methode) if methode else ""}</p></div><div class="t fit" data-max=44 data-h=900 '
                        f'style="top:310px;height:900px"><div class=row>{werte}</div>{tipp}{weitere}</div>'))
    dank = f'<p class=k style="margin-bottom:30px">Dieses Rezept kam von {e(r["credit"])}</p>' if r.get("credit") else ""
    aus.append(("", f'<img class=bg src="{foto}" style="filter:blur(7px);transform:scale(1.04)">'
                    '<div class=g style="background:#120a04cc"></div><div class=t style="top:190px">' + dank +
                    '<h2 style="font-size:170px">Was kommt bei dir auf den Rost?</h2><p style="margin-top:44px;'
                    'font-size:50px">Reich dein Rezept bei der Grillbibel ein. Foto, Video, Link oder ein paar Zeilen '
                    'genügen.</p><p style="margin-top:56px;font:46px/1.4 P;color:#ff8a5c">Alle Rezepte und das '
                    'Formular: Link in der Bio</p></div>'))
    return aus


def chrome():
    for name in CHROME:
        if shutil.which(name):
            return shutil.which(name)
    raise RuntimeError("Kein Chrome gefunden (wird fuer die Beitragsbilder gebraucht)")


def baue_bilder(rezept, foto_pfad, ordner, praefix, variante=None):
    """Schreibt <praefix>1.jpg ... und gibt die Dateinamen zurueck."""
    v = variante or rezept["varianten"][0]
    schriften = {k: datei(os.path.join(gd.ASSETS, "fonts", f)) for k, f in
                 (("bebas", "BebasNeue.ttf"), ("mono", "PlexMono-SemiBold.ttf"), ("serif", "SourceSerif4.ttf"))}
    with open(foto_pfad, "rb") as f:
        foto = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
    alle = seiten(rezept, v, foto)
    gesamt = len(alle)
    namen = []
    os.makedirs(ordner, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for i, (klasse, koerper) in enumerate(alle, 1):
            fuss = f'<div class=foot><span>Grillbibel · {e(rezept["name"])}</span><span>{i}/{gesamt}</span></div>'
            seite = os.path.join(tmp, f"{i}.html")
            with open(seite, "w", encoding="utf-8") as f:
                f.write(f'<!doctype html><meta charset=utf-8><style>{STIL % schriften}</style>'
                        f'<body class="{klasse}">{koerper}{fuss}{PASSEND}')
            png = os.path.join(tmp, f"{i}.png")
            subprocess.run([chrome(), "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                            "--allow-file-access-from-files", "--force-device-scale-factor=1",
                            "--virtual-time-budget=4000", "--window-size=1080,1350", f"--screenshot={png}",
                            datei(seite)], check=True, capture_output=True, timeout=90)
            name = f"{praefix}{i}.jpg"
            Image.open(png).convert("RGB").crop((0, 0, 1080, 1350)).save(os.path.join(ordner, name), quality=92)
            namen.append(name)
    return namen


def mit_musik(ordner, bilder, nummer=0):
    """Macht aus jeder Seite ein Video mit Musik. Eigene Stuecke (assets/grillbibel/musik) laufen von Seite zu
    Seite weiter, sonst spielt leise das erzeugte Riff. Gibt die Namen der Videos zurueck."""
    eigene = ton.eigene_musik(os.path.join(gd.ASSETS, "musik"), nummer)
    namen = []
    with tempfile.TemporaryDirectory() as tmp:
        stueck = eigene or os.path.join(tmp, "riff.wav")
        if not eigene:
            ton.erzeuge(stueck, MUSIK_DAUER, [], [], MUSIK_DAUER, MUSIK_DAUER, nummer, zischen=False)
        filter_ = "loudnorm=I=-18:TP=-2" if eigene else "lowpass=f=5000,volume=0.6"
        for i, bild in enumerate(bilder):
            name = os.path.splitext(bild)[0] + ".mp4"
            quelle = ["-stream_loop", "-1", "-ss", str(i * MUSIK_DAUER)] if eigene else []
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-loop", "1", "-framerate", "30", "-i",
                            os.path.join(ordner, bild), *quelle, "-i", stueck, "-map", "0:v", "-map", "1:a", "-t",
                            str(MUSIK_DAUER), "-af", filter_, "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
                            "-tune", "stillimage", "-g", "60", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                            "-ar", "48000", "-movflags", "+faststart", os.path.join(ordner, name)],
                           check=True, timeout=180)
            os.remove(os.path.join(ordner, bild))
            namen.append(name)
    return namen


def story_bild(rezept, foto_pfad, ziel):
    """Hinweis fuer die Story (9:16): Rezeptfoto als Karte vor dem unscharfen Foto."""
    foto = ImageOps.fit(Image.open(foto_pfad).convert("RGB"), (1080, 1920)).filter(ImageFilter.GaussianBlur(14))
    im = ImageEnhance.Brightness(foto).enhance(.38)
    karte = ImageOps.fit(Image.open(foto_pfad).convert("RGB"), (800, 1000), Image.LANCZOS)
    im.paste(karte, (140, 540))
    d = ImageDraw.Draw(im)

    def zeile(t, schrift, groesse, y, farbe):
        while True:
            f = ImageFont.truetype(os.path.join(gd.ASSETS, "fonts", schrift), groesse)
            if d.textlength(t, font=f) <= 920 or groesse <= 30:
                break
            groesse -= 4
        d.text((540, y), t, font=f, fill=farbe, anchor="mm")

    zeile("NEU IM PROFIL", "PlexMono-SemiBold.ttf", 44, 300, (255, 138, 92))
    zeile(rezept["name"].upper(), "BebasNeue.ttf", 170, 420, (255, 240, 214))
    zeile("Ganzes Rezept zum Durchwischen", "PlexMono-SemiBold.ttf", 42, 1610, (255, 240, 214))
    im.save(ziel, quality=92)
    return ziel


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rezept", required=True)
    parser.add_argument("--ordner", required=True)
    parser.add_argument("--rezepte")
    parser.add_argument("--fotos", required=True, help="lokaler Ordner mit Rezeptfotos")
    args = parser.parse_args()
    r = next(x for x in gd.lade_rezepte(args.rezepte) if x["url"] == args.rezept)
    print(baue_bilder(r, os.path.join(args.fotos, r["bild"]), args.ordner, "seite_"))


if __name__ == "__main__":
    main()
