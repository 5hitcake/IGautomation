"""Gemeinsame Daten fuer die Grillbibel-Automatik: Rezepte (live von der Website), Reel-Texte, Log.

Die Website erzeugt rezepte.json bei jedem Rezept-Update selbst (Repo 5hitcake/Grillbibel, build.py).
Neue Rezepte, auch von der Community, landen damit automatisch in der Auswahl.
"""
import json
import os
import re
import time

import requests

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
ASSETS = os.path.join(ROOT, "assets", "grillbibel")
TEXTE = os.path.join(ROOT, "content", "grillbibel", "reels.json")
LOG = os.path.join(ROOT, "grillbibel_posted_log.json")
AUSGABE = os.path.join(ROOT, "out_grillbibel")
SEITE = os.environ.get("GRILLBIBEL_SEITE", "https://diegrillbibel.de/")
QUELLE = "https://raw.githubusercontent.com/5hitcake/Grillbibel/main/"  # dieselben Dateien, falls die Seite ausfaellt
MEDIEN_BRANCH = "grillbibel-media"
SPEZIAL_BRANCH = "grillbibel-spezial"  # von Hand gebaute Reels: <url>.mp4
METHODEN = {"gas": "Gasgrill", "kohle": "Holzkohle", "dutch": "Dutch Oven", "ohne": "Ohne Grill",
            "spiess": "Drehspieß", "biercan": "Bier Can (Gas)", "biercan-kohle": "Bier Can (Kohle)", "butterfly": "Butterfly (Gas)",
            "method53": "5-3-Methode", "method4211": "4-2-1-1-Methode"}

# Woerter in einer Zutat -> Bild, fuer neue Rezepte ohne eigenen Eintrag in reels.json
STICHWORTE = [
    ("brühe|fond\\b", "saft"),
    ("schweinenacken|schulter|gulasch vom schwein", "schweinenacken"), ("brisket", "brisket"),
    ("spare ?ribs|rippchen", "ribs"), ("nackensteak", "nackensteak"), ("steak|ribeye", "ribeye"),
    ("(?<!ge)hack", "hack"), ("gulasch|rind|wild|reh|hirsch", "rindfleisch"), ("bacon|speck", "bacon"),
    ("wings", "wings"), ("keule|schenkel", "haehnchenkeulen"), ("hähnchen|huhn", "haehnchen"),
    ("pute", "putenbrust"), ("lachs", "lachs"), ("garnele", "garnelen"), ("lammkeule", "lammkeule"),
    ("lamm", "lammkarree"), ("wurst|würst", "bratwurst"), ("süßkartoffel|kartoffel", "kartoffeln"),
    ("rote zwiebel", "zwiebel_rot"), ("zwiebel|schalotte", "zwiebel"), ("knoblauch", "knoblauch"),
    ("tomatenmark|passata|passiert", "tomatensauce"), ("tomate", "tomaten"), ("paprikapulver|rub|gewürz", "rub"),
    ("paprika", "paprika"), ("möhre|karotte", "moehren"), ("maismehl|polenta", "maismehl"), ("mais", "mais"),
    ("feta", "feta"), ("burrata|mozzarella", "burrata"), ("camembert|brie", "brie"), ("cheddar", "cheddar"),
    ("frischkäse", "frischkaese"), ("käse|parmesan", "kaese"), ("baguette", "baguette"), ("brot", "brot"),
    ("butter", "butter"), ("nudel|pasta|makkaroni", "nudeln"), ("zucchini", "zucchini"), ("aubergine", "aubergine"),
    ("gewürzgurke|essiggurke", "gewuerzgurken"), ("gurke", "gurke"), ("kidney|bohne", "kidneybohnen"),
    ("avocado", "avocado"), ("chili|jalape", "chili"), ("bier", "bier"), ("whisk|bourbon|cognac|\\brum\\b", "bourbon"),
    ("apfelsaft|cola", "saft"), ("honig", "honig"), ("ahornsirup", "ahornsirup"), ("senf", "senf"),
    ("mayo", "mayo"), ("ketchup", "ketchup"), ("bbq-?sauce|bbq-?soße", "bbqsauce"),
    ("joghurt|quark|schmand|sahne", "joghurt"), ("\\bei\\b|eier\\b|eigelb", "ei"), ("limette", "limette"), ("zitrone", "zitrone"),
    ("orange", "orange"), ("ananas", "ananas"), ("mango", "mango"), ("rosmarin|thymian", "rosmarin"),
    ("petersilie|schnittlauch|kräuter|dill", "kraeuter"), ("öl", "oel"), ("salz|pfeffer", "salz_pfeffer"),
]


def glatt(t):
    """Kleinigkeiten glaetten, die auf der Website als Abzeichen oder Tabelle dargestellt sind."""
    t = re.sub(r"\s+([.,;:])(?=\s|$)", r"\1", t)
    t = re.sub(r"\s*\((?:siehe|s\.) [^)]*\)", "", t)
    t = re.sub(r"^optional (?=[A-ZÄÖÜ])", "Optional: ", t)
    return re.sub(r"(?<=\w) optional(?=$|:| —|,)", " (optional)", t)


def _aufbereiten(rezepte):
    for r in rezepte:
        for v in r["varianten"]:
            v["zutaten"] = [glatt(z) for z in v["zutaten"]]
            v["schritte"] = [{k: glatt(x) for k, x in s.items()} for s in v["schritte"]]
            v["tipp"] = glatt(v["tipp"])
            v["dazu"] = [{"titel": re.sub(r'^Standard-(?=[A-ZÄÖÜ])', "", glatt(d["titel"])), "text": re.sub(r"^\(Standard[^)]*\):?\s*", "", glatt(d["text"]))}
                         for d in v.get("dazu", [])]  # Rubs, Marinaden, Sossen
    return rezepte


def hole(url, wartezeiten=(5, 20, 45)):
    """GET mit Geduld: antwortet die Website nicht, mehrmals versuchen, dann dieselbe Datei direkt von GitHub."""
    ziele = [(url, w) for w in (0, *wartezeiten)]
    if url.startswith(SEITE):
        ziele.append((QUELLE + url[len(SEITE):], 0))
    for i, (ziel, warten) in enumerate(ziele):
        time.sleep(warten)
        try:
            resp = requests.get(ziel, timeout=60)
            if resp.status_code < 500 and resp.status_code != 429:
                return resp
            fehler = f"HTTP {resp.status_code}"
        except requests.RequestException as exc:
            fehler = type(exc).__name__
            if i == len(ziele) - 1:
                raise
        print(f"::warning::{ziel} antwortet nicht ({fehler})")
    return resp


def lade_rezepte(quelle=None):
    """Alle Rezepte. quelle: lokaler Pfad (Tests) oder None = live von der Website."""
    if quelle:
        with open(quelle, encoding="utf-8") as f:
            return _aufbereiten(json.load(f)["rezepte"])
    resp = hole(SEITE + "rezepte.json")
    resp.raise_for_status()
    return _aufbereiten(resp.json()["rezepte"])


def lade_log(pfad=LOG):
    if os.path.exists(pfad):
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    return {"reels": [], "beitraege": []}


def speichere_log(log, pfad=LOG):
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=1)
        f.write("\n")


def bild_fuer(zutat):
    text = re.split(r",|\s—\s|\(", zutat.lower())[0]  # Hinweise wie "fein gehackt" nicht mitlesen
    for muster, name in STICHWORTE:
        if re.search(muster, text):
            return name
    return None


def kurz(zutat, laenge=20):
    """'800 g Gulaschfleisch, in Würfeln' -> ('800 g Gulaschfleisch', 'in Würfeln')"""
    t = re.sub(r"\s*\([^)]*\)", "", zutat)
    t = re.split(r"\s+—\s+", t)[0]
    kopf, _, rest = t.partition(",")
    kopf = re.sub(r"\s+pro Person$|\s+optional$", "", kopf).strip()
    if len(kopf) > laenge:
        kopf = kopf[:laenge + 1].rsplit(" ", 1)[0]
    return kopf, rest.strip()[:26].rsplit(",", 1)[0]


def bild_da(name):
    return os.path.exists(os.path.join(ASSETS, "zutaten", f"{name}.webp"))


def bilder_fertig(rezept):
    """Gibt es zu mindestens drei (oder allen) Zutaten des Reels schon ein freigestelltes Bild?"""
    namen = [z[0] for z in texte_fuer(rezept, nur_fertige=False)["zutaten"]]
    return sum(map(bild_da, namen)) >= min(3, len(namen))


def texte_fuer(rezept, alle=None, nur_fertige=True):
    """Texte fuers Reel; Zutaten ohne Bild fallen weg, solange noch eine mit Bild uebrig bleibt."""
    t = _texte(rezept, alle)
    if nur_fertige:
        t = {**t, "zutaten": [z for z in t["zutaten"] if bild_da(z[0])] or t["zutaten"]}
    return t


def _texte(rezept, alle=None):
    """Hook, Pointe und Zutaten fuers Reel. Ohne eigenen Eintrag werden sie aus dem Rezept abgeleitet."""
    if alle is None:
        with open(TEXTE, encoding="utf-8") as f:
            alle = json.load(f)
    if rezept["url"] in alle:
        return alle[rezept["url"]]
    zutaten, gesehen = [], set()
    for z in rezept["varianten"][0]["zutaten"]:
        bild = bild_fuer(z)
        if bild and bild not in gesehen:
            gesehen.add(bild)
            zutaten.append([bild, *kurz(z)])
        if len(zutaten) == 4:
            break
    if not zutaten:
        zutaten = [["rub", "Gewürze", "nach Rezept"]]
    worte = []
    for z in zutaten[:3]:
        wort = re.sub(r"^[\d.,½¼¾⅛–\- ]*(g|kg|ml|l|EL|TL|Stk|Dose[n]?|Bund|Prise|Scheiben)?\s+", "", z[1]).split(" ")[-1]
        worte.append((wort or z[1]).strip(".") + ".")
    return {"hook": worte, "pointe": rezept["name"] + ".", "zutaten": zutaten}
