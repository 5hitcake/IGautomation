"""Steuert die Grillbibel-Posts (@grillbibel, frueher @kaufkraft.check).

  python grillbibel_post.py pruefen                      Ist das Profil umbenannt? (GITHUB_OUTPUT bereit=true/false)
  python grillbibel_post.py bauen --art reel             naechstes Reel bauen
  python grillbibel_post.py bauen --art beitrag          Wischbeitrag zum Reel von vor zwei Tagen bauen
  python grillbibel_post.py bauen --art reel --rezept steak
  python grillbibel_post.py vorschau                     Reel fuer morgen bauen, per Telegram schicken und festlegen
  python grillbibel_post.py morgen                       dessen Web-Fassung fuer das Rezept des Tages bauen
  python grillbibel_post.py merken                       nach dem Veroeffentlichen ins Log schreiben

'bauen' legt alles unter out_grillbibel/ ab: medien/ (kommt auf den Branch grillbibel-media) und next_post.json.
"""
import argparse
import hashlib
import json
import os
import random
import shutil
import subprocess
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import cv2
import grillbibel_auswahl as wahl
import grillbibel_beitrag as beitrag
import grillbibel_daten as gd
import grillbibel_reel as reel
import grillbibel_telegram as tg

NAECHSTER = os.path.join(gd.AUSGABE, "next_post.json")
STORY = os.path.join(gd.AUSGABE, "next_story.json")
PLAN = os.path.join(gd.ROOT, "grillbibel_vorschau.json")  # das schon zur Pruefung verschickte Reel
MEDIEN = os.path.join(gd.AUSGABE, "medien")
MORGEN = os.path.join(gd.AUSGABE, "morgen")  # kommt auf den Branch grillbibel-morgen
AUFGABEN = {
    "reel": ["Schick das dem, der am Wochenende am Grill steht.", "Wen lädst du dazu ein? Markier ihn. 👇",
             "Schon mal so gemacht? Schreib’s in die Kommentare. 👇", "Würdest du das essen? Ja oder nein? 👇"],
    "beitrag": ["Speicher dir den Beitrag fürs nächste Grillen. 📌", "Durchwischen, speichern, nachgrillen. 📌",
                "Alles drin: Zutaten, Schritte, Zeiten. Speichern lohnt sich. 📌"],
}
ANZEIGEN = True  # Partner-Hinweis (Ankerkraut) in Wischbeitraegen, wenn das Rezept einen hat; False = aus
KATEGORIE_TAGS = {
    "rind": ["#beef", "#steak"], "schwein": ["#bbq", "#schweinefleisch"], "gefluegel": ["#chicken", "#hähnchen"],
    "fisch": ["#fischgrillen", "#seafood"], "beilagen": ["#beilagen", "#grillbeilagen"],
    "sossen": ["#bbqsauce", "#grillsauce"], "suppen": ["#eintopf", "#dutchoven"], "wild": ["#wildfleisch", "#wild"],
    "sonstiges": ["#bbq", "#fingerfood"],
}


def heute():
    return datetime.now(ZoneInfo("Europe/Berlin")).date().isoformat()


def caption(rezept, texte, art, rng=random):
    zeile = " ".join(texte["hook"]) + " " + texte["pointe"]
    teile = [f"{zeile} 🔥" if art == "reel" else f"{rezept['name']}: das ganze Rezept zum Wischen. 👉", "",
             rezept["beschreibung"], "", rng.choice(AUFGABEN[art]), "",
             "📖 Alle Mengen, Zeiten und Tipps: Link in der Bio."]
    werbung = rezept.get("anzeige") if ANZEIGEN and art == "beitrag" else None
    if werbung:  # Kennzeichnung ganz vorne, damit sie ohne "mehr" sichtbar ist
        teile[0] = "Anzeige | " + teile[0]
        teile.append(f"🧂 {werbung['einleitung']}: {werbung['produkt']}. Link beim Rezept auf diegrillbibel.de")
    if rezept.get("credit"):
        teile.append(f"🙌 Eingereicht von {rezept['credit']}. Danke!")
    teile += ["Dein Rezept in der Grillbibel? Einreichen über den Link in der Bio.", "", "Bilder mit KI erstellt oder "
              "bearbeitet.", ""]
    tags = ["#grillbibel", "#grillen", "#grillrezepte", *KATEGORIE_TAGS.get(rezept["kategorie"], ["#bbq"])]
    if rezept["methoden"] == ["dutch"]:
        tags[-1] = "#dutchoven"
    teile.append(" ".join(list(dict.fromkeys(tags))[:5]))  # Instagram: hoechstens 5
    return "\n".join(teile)


def tiktok_caption(rezept, texte):
    return (f"{' '.join(texte['hook'])} {texte['pointe']} 🔥 {rezept['name']}, das ganze Rezept steht in der Grillbibel (Link in der Bio). "
            "#grillen #grillrezepte #bbq #grillbibel #fyp")


def lade(url, ziel):
    resp = gd.hole(url)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    with open(ziel, "wb") as f:
        f.write(resp.content)
    return ziel


def spezial_reel(url, ziel):
    repo = os.environ.get("GITHUB_REPOSITORY", "5hitcake/IGautomation")
    return lade(f"https://raw.githubusercontent.com/{repo}/{gd.SPEZIAL_BRANCH}/{url}.mp4", ziel)


def laenge(video):
    cap = cv2.VideoCapture(video)
    return cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 30)


def baue_reel(rezept, ziel):
    """Handgebautes Reel, falls vorhanden (dann True), sonst aus der Vorlage."""
    if spezial_reel(rezept["url"], ziel):
        print("Handgebautes Reel verwendet.")
        return True
    reel.baue(rezept).rendern(ziel)
    return False


def stand(rezept):
    """Kennung des Reels: aendert sich nur, wenn Rezept, Reel-Texte oder Bauplan sich aendern. Die Website laedt
    das Video nach dem Posten nur dann noch einmal, wenn es seit der Vorschau verbessert wurde."""
    fest = {k: v for k, v in rezept.items() if k not in ("datum", "reel_datum", "pin")}
    h = hashlib.sha1(json.dumps([fest, gd.texte_fuer(rezept)], sort_keys=True, ensure_ascii=False).encode())
    for name in ("grillbibel_reel.py", "grillbibel_vorgang.py"):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), name), "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:12]


def web_fassung(rezept, quelle, handgebaut, tag, ordner=None):
    """Kleine Fassung fuers 'Rezept des Tages' am Tag `tag` auf der Website (holt sich deren eigener Workflow)."""
    ordner = ordner or os.path.join(MEDIEN, "web")
    os.makedirs(ordner, exist_ok=True)
    basis = os.path.join(ordner, rezept["url"])
    if not handgebaut:  # auf der Website ergibt "Link in der Bio" keinen Sinn
        quelle = reel.baue(rezept, ohne_bio=True).rendern(os.path.join(gd.AUSGABE, "web_roh.mp4"))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", quelle, "-vf", "scale=720:-2", "-c:v", "libx264", "-crf",
                    "26", "-preset", "medium", "-maxrate", "2400k", "-bufsize", "4800k", "-pix_fmt", "yuv420p", "-c:a",
                    "aac", "-b:a", "112k", "-movflags", "+faststart", basis + ".mp4"], check=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{laenge(quelle) - 1.2:.2f}", "-i", basis + ".mp4",
                    "-frames:v", "1", "-q:v", "4", basis + ".jpg"], check=True)
    with open(os.path.join(ordner, "tag.json"), "w", encoding="utf-8") as f:
        json.dump({"url": rezept["url"], "tag": tag, "stand": stand(rezept)}, f)


def ausgabe(**werte):
    pfad = os.environ.get("GITHUB_OUTPUT")
    for k, v in werte.items():
        print(f"{k}={v}")
        if pfad:
            with open(pfad, "a", encoding="utf-8") as f:
                f.write(f"{k}={v}\n")


def geplant(rezepte, log, pfad=PLAN):
    """Das Reel, das Jan schon zur Pruefung bekommen hat, damit genau dieses kommt. Sonst None."""
    if not os.path.exists(pfad):
        return None
    with open(pfad, encoding="utf-8") as f:
        plan = json.load(f)
    if plan["nach"] != len(log["reels"]) or plan["url"] in wahl.PAUSE:
        return None  # veraltet oder inzwischen pausiert
    return next((r for r in rezepte if r["url"] == plan["url"]), None)


def vorschau():
    """Einen Tag vorher: naechstes Reel bauen und per Telegram schicken. Laeuft nur einmal je Reel."""
    rezepte, log = gd.lade_rezepte(), gd.lade_log()
    if geplant(rezepte, log):
        print("Vorschau ist schon verschickt.")
        return ausgabe(verschickt="false")
    rezept = wahl.naechstes_reel(rezepte, log, gd.bilder_fertig)
    os.makedirs(gd.AUSGABE, exist_ok=True)
    video = os.path.join(gd.AUSGABE, "vorschau.mp4")
    baue_reel(rezept, video)
    if not tg.video(video, f"👀 Nächstes Reel zur Prüfung: {rezept['name']}\nGeht morgen gegen 10 Uhr (Buenos Aires) automatisch "
                    "raus. Passt etwas nicht, sag Claude vorher Bescheid. Sonst musst du nichts tun."):
        raise SystemExit("Vorschau konnte nicht verschickt werden.")
    with open(PLAN, "w", encoding="utf-8") as f:
        json.dump({"url": rezept["url"], "nach": len(log["reels"]), "verschickt": heute()}, f)
        f.write("\n")
    return ausgabe(verschickt="true")


def naechster_tag(log):
    """Tag, an dem das naechste Reel kommt: der Tag nach dem letzten, aber nie in der Vergangenheit."""
    if not log["reels"]:
        return heute()
    return max(heute(), (date.fromisoformat(log["reels"][-1]["datum"]) + timedelta(days=1)).isoformat())


def morgen():
    """Web-Fassung des geplanten Reels, damit die Website schon um Mitternacht darauf wechseln kann."""
    rezepte, log = gd.lade_rezepte(), gd.lade_log()
    rezept = geplant(rezepte, log)
    if rezept is None:
        print("Noch kein Reel festgelegt.")
        return ausgabe(bereit="false")
    shutil.rmtree(MORGEN, ignore_errors=True)
    os.makedirs(MORGEN)
    roh = os.path.join(gd.AUSGABE, "morgen_roh.mp4")
    web_fassung(rezept, roh, bool(spezial_reel(rezept["url"], roh)), naechster_tag(log), MORGEN)
    return ausgabe(bereit="true")


def bauen(art, url=None):
    rezepte, log = gd.lade_rezepte(), gd.lade_log()
    if url:
        rezept = next((r for r in rezepte if r["url"] == url), None)
        if rezept is None:
            raise SystemExit(f"Rezept '{url}' gibt es nicht. Moeglich: " + ", ".join(r["url"] for r in rezepte))
    else:
        rezept = (geplant(rezepte, log) or wahl.naechstes_reel(rezepte, log, gd.bilder_fertig)) if art == "reel" else \
            wahl.naechster_beitrag(rezepte, log, fertig=gd.bilder_fertig)
    print(f"{art}: {rezept['name']}")
    shutil.rmtree(gd.AUSGABE, ignore_errors=True)
    os.makedirs(MEDIEN)
    stempel = datetime.now().strftime("%Y%m%d%H%M")
    text = caption(rezept, gd.texte_fuer(rezept), art, random.Random(stempel + rezept["url"]))
    post = {"caption": text, "branch": gd.MEDIEN_BRANCH, "rezept": rezept["url"], "name": rezept["name"],
            "art": art}
    if art == "reel":
        roh = os.path.join(MEDIEN, f"reel_{stempel}_{rezept['url']}.mp4")
        handgebaut = baue_reel(rezept, roh)
        web_fassung(rezept, roh, handgebaut, heute())
        post.update(type="reel", file=os.path.basename(roh), thumb_offset=int((laenge(roh) - 1.0) * 1000),
                    tiktok_caption=tiktok_caption(rezept, gd.texte_fuer(rezept)))
        story = os.path.basename(roh)  # dasselbe Video, passt schon in 9:16
    else:
        praefix = f"seite_{stempel}_"
        foto = lade(gd.SEITE + rezept["bild"], os.path.join(gd.AUSGABE, "foto.jpg"))
        varianten = rezept["varianten"]
        variante = varianten[len(log["beitraege"]) % len(varianten)]
        if variante["bild"] and variante["bild"] != rezept["bild"]:
            foto = lade(gd.SEITE + variante["bild"], os.path.join(gd.AUSGABE, "foto.jpg")) or foto
        bilder = beitrag.baue_bilder(rezept, foto, MEDIEN, praefix, variante)
        post.update(type="carousel", files=beitrag.mit_musik(MEDIEN, bilder, len(log["beitraege"])))
        story = f"story_{stempel}.jpg"
        beitrag.story_bild(rezept, foto, os.path.join(MEDIEN, story))
    with open(STORY, "w", encoding="utf-8") as f:
        json.dump({"type": "story", "file": story, "branch": gd.MEDIEN_BRANCH}, f)
    with open(NAECHSTER, "w", encoding="utf-8") as f:
        json.dump(post, f, ensure_ascii=False, indent=1)
    print(text)
    return ausgabe(gebaut="true", rezept=rezept["url"])


def merken():
    with open(NAECHSTER, encoding="utf-8") as f:
        post = json.load(f)
    log = gd.lade_log()
    log["reels" if post["art"] == "reel" else "beitraege"].append({"url": post["rezept"], "datum": heute()})
    gd.speichere_log(log)


def pruefen():
    """Erst posten, wenn das Profil auf die Grillbibel umgestellt ist. So landet nichts auf dem alten Profil."""
    from publish import current_username

    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        print("::warning::WOE_ACCOUNT_TOKEN fehlt")
        return ausgabe(bereit="false")
    name = current_username(token)
    bereit = "grill" in name.lower()
    if not bereit:
        hinweis = (f"Grillbibel wartet: Das Instagram-Profil heisst noch @{name}. Sobald der Nutzername "
                   "'grill' enthaelt (z. B. grillbibel), startet das automatische Posten von selbst.")
        print(f"::notice::{hinweis}")
    return ausgabe(bereit="true" if bereit else "false", nutzername=name)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="befehl", required=True)
    b = sub.add_parser("bauen")
    b.add_argument("--art", choices=["reel", "beitrag"], required=True)
    b.add_argument("--rezept", default="")
    sub.add_parser("merken")
    sub.add_parser("pruefen")
    sub.add_parser("vorschau")
    sub.add_parser("morgen")
    args = parser.parse_args()
    if args.befehl == "bauen":
        bauen(args.art, args.rezept.strip() or None)
    elif args.befehl == "merken":
        merken()
    elif args.befehl == "vorschau":
        vorschau()
    elif args.befehl == "morgen":
        morgen()
    else:
        pruefen()


if __name__ == "__main__":
    main()
