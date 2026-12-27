"""Echtes Foto als Vorlage fuer reale Personen (Wikipedia-Hauptbild ueber Wikimedia Commons).

Warum: Die Bild-KI trifft echte Gesichter nicht (Stallone, Clint Eastwood 25./26.12.: "sieht aus wie
irgendwer"). Das Hauptbild des Wikipedia-Artikels zeigt die Person wirklich.

Nur frei lizenzierte Bilder von Commons (gemeinfrei, CC0, CC BY, CC BY-SA). Lokale "Fair use"-Bilder
der englischen Wikipedia werden nie genommen. Urheber und Lizenz kommen in die Caption (credit_line).

  python scripts/wiki_photo.py "Clint Eastwood" /tmp/clint.jpg
"""
import html
import re
import sys
import time
import urllib.parse

import requests

# Wikimedia verlangt einen aussagekraeftigen User-Agent (sonst 429/403)
UA = {"User-Agent": "IGautomation-stringart/1.0 (https://github.com/5hitcake/IGautomation; string-art bot)"}
# Lizenzen, die eine Bearbeitung (Fadenbild) mit Namensnennung erlauben
FREE = re.compile(r"^(public domain|pd\b|pd-|cc0|cc[- ]by(-sa)?[- ]\d|cc[- ]by(-sa)?$)", re.I)
NONFREE = re.compile(r"(fair use|non-?free|\bnc\b|\bnd\b)", re.I)


def _get(url, **params):
    """GET mit kurzen Wartezeiten bei 429 (Wikimedia drosselt geteilte IPs, z. B. GitHub-Runner)."""
    for wait in (5, 15, 30, None):
        r = requests.get(url, params=params or None, headers=UA, timeout=30)
        if r.status_code != 429 or wait is None:
            r.raise_for_status()
            return r
        try:
            wait = max(wait, min(60, int(r.headers.get("Retry-After", 0))))
        except ValueError:
            pass
        print(f"Wikimedia: zu viele Anfragen - warte {wait} s")
        time.sleep(wait)


def lead_image_name(title, lang="en"):
    """Dateiname des Hauptbilds eines Wikipedia-Artikels (oder None)."""
    page = urllib.parse.quote(title.replace(" ", "_"))
    url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{page}"
    data = _get(url).json()
    src = (data.get("originalimage") or data.get("thumbnail") or {}).get("source", "").split("?", 1)[0]
    if not src:
        return None
    name = urllib.parse.unquote(src.rsplit("/", 1)[-1])
    if "/thumb/" in src:  # .../thumb/a/ab/Name.jpg/320px-Name.jpg -> Name.jpg
        name = urllib.parse.unquote(src.split("/thumb/", 1)[1].split("/")[2])
    return name


def clean(text):
    text = re.sub(r"<[^>]+>", "", html.unescape(text or ""))
    return re.sub(r"\s+", " ", text).strip()


def license_ok(short, nonfree_flag=""):
    """Nur freie Lizenzen, die Bearbeitungen erlauben (keine NC/ND, kein Fair use)."""
    short = (short or "").strip()
    if not short or str(nonfree_flag).lower() in ("true", "1"):
        return False
    return bool(FREE.match(short)) and not NONFREE.search(short)


def commons_info(name, width=1280):  # Standardgroesse (Wikimedia: nur gelistete Thumbnail-Breiten)
    """Commons-Metadaten -> {url, artist, license, page} oder None (nicht auf Commons / unfrei)."""
    data = _get("https://commons.wikimedia.org/w/api.php", action="query", format="json",
                titles=f"File:{name}", prop="imageinfo", iiprop="url|extmetadata",
                iiurlwidth=width).json()
    page = next(iter(data.get("query", {}).get("pages", {}).values()), {})
    if "missing" in page or not page.get("imageinfo"):
        return None  # lokales Bild der Wikipedia (meist Fair use) -> nie verwenden
    info = page["imageinfo"][0]
    meta = info.get("extmetadata", {})
    val = lambda k: (meta.get(k) or {}).get("value", "")  # noqa: E731
    lic = clean(val("LicenseShortName"))
    if not license_ok(lic, val("NonFree")):
        print(f"Foto {name}: Lizenz '{lic}' nicht frei genug - nicht verwendet")
        return None
    artist = clean(val("Artist"))[:80] or "unknown"
    return {"url": info.get("thumburl") or info["url"], "original": info["url"], "artist": artist,
            "license": lic, "page": info.get("descriptionurl", "")}


def fetch(title, path, lang="en"):
    """Freies Hauptbild des Artikels nach path laden. -> Infos (mit credit) oder None."""
    try:
        name = lead_image_name(title, lang)
        if not name:
            print(f"Foto {title}: kein Hauptbild")
            return None
        info = commons_info(name)
        if not info:
            return None
        try:
            data = _get(info["url"]).content
        except requests.RequestException:  # verkleinerte Fassung nicht erreichbar -> Original
            data = _get(info["original"]).content
        with open(path, "wb") as f:
            f.write(data)
    except Exception as e:  # noqa: BLE001 - kein Foto -> Aufrufer entscheidet
        print(f"Foto {title} nicht geladen: {e}")
        return None
    info["credit"] = credit_line(info)
    print(f"Foto {title}: {info['credit']}")
    return info


def credit_line(info):
    lic = info["license"]
    if re.match(r"public domain|pd\b|pd-|cc0", lic, re.I):
        return f"📷 Reference photo: {info['artist']} (public domain, Wikimedia Commons)"
    return f"📷 Reference photo: {info['artist']}, {lic}, via Wikimedia Commons (adapted)"


if __name__ == "__main__":
    print(fetch(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "en"))
