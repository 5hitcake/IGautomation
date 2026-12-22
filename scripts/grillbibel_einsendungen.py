"""Meldet neue Einsendungen der Grillbibel (Rezepte und Nachgegrillt-Fotos) per Telegram,
dazu einmal am Tag (ab 12 Uhr UTC) die Besucherzahlen von gestern.

Laeuft in GitHub Actions. Der Zugang zur Supabase-Funktion braucht kein Secret: Der Ablauf weist sich mit
einem kurzlebigen Token von GitHub aus. Die Logs sind oeffentlich, deshalb nie Inhalte ausgeben.
"""
import os
import sys
import time

import requests
from grillbibel_telegram import telegram

FUNKTION = "https://lecciiekoeprcihwnquy.supabase.co/functions/v1/grillbibel-einsendungen"
SEITE = "https://diegrillbibel.de/"
SUPABASE = "https://supabase.com/dashboard/project/lecciiekoeprcihwnquy/editor"
METHODEN = {"gas": "Gasgrill", "kohle": "Holzkohle", "dutch": "Dutch Oven", "ohne": "ohne Grill"}


def ausweis():
    r = requests.get(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"], params={"audience": "grillbibel-einsendungen"},
                     headers={"Authorization": f"Bearer {os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN']}"}, timeout=30)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['value']}"}


def rezept_text(r):
    zeilen = [f"🔥 Neues Rezept: {r.get('title') or 'ohne Titel'}"]
    von = " · ".join(x for x in (r.get("author_name"), r.get("contact")) if x)
    if von:
        zeilen.append(f"Von: {von}")
    if r.get("methods"):
        zeilen.append("Methode: " + ", ".join(METHODEN.get(m, m) for m in r["methods"]))
    if r.get("link"):
        zeilen.append(f"Link: {r['link']}")
    for titel, feld in (("Beschreibung", "description"), ("Zutaten", "ingredients"), ("Zubereitung", "steps")):
        text = (r.get(feld) or "").strip()
        if text:
            zeilen.append(f"\n{titel}:\n{text[:1100]}{' …' if len(text) > 1100 else ''}")
    for i, url in enumerate(r.get("dateien") or [], 1):
        zeilen.append(f"\n📎 Datei {i} (7 Tage abrufbar): {url}")
    zeilen.append(f"\nAlles in der Datenbank (Nr. {r['id']}): {SUPABASE}")
    return "\n".join(zeilen)[:4096]


def foto_text(f):
    zeilen = [f"📸 Neues Nachgegrillt-Foto: {f['recipe_slug']}"]
    if f.get("author_name"):
        zeilen.append(f"Von: {f['author_name']}")
    if f.get("comment"):
        zeilen.append(f["comment"][:400])
    zeilen.append(f"Rezept: {SEITE}rezepte/{f['recipe_slug']}/")
    zeilen.append(f"Freigeben: grillbibel_cook_photos, Nr. {f['id']}, approved auf true")
    return "\n".join(zeilen)[:1024]


def melde_foto(f):
    if f.get("url") and telegram("sendPhoto", {"photo": f["url"], "caption": foto_text(f)}):
        return True
    return telegram("sendMessage", {"text": f"{foto_text(f)}\n{f.get('url') or ''}"})


HERKUNFT = {"instagram": "Instagram", "tiktok": "TikTok", "suche": "Suchmaschine", "direkt": "direkt", "andere": "andere Seiten"}


def tausender(n):
    return f"{n:,}".replace(",", ".")


def statistik_text(s):
    def summe(art, zeitraum):
        return s["summen"].get(art, {}).get(zeitraum, 0)

    def liste(titel, art, namen=None):
        zeilen = [f"{i}. {(namen or {}).get(z) or z.replace('-', ' ').title()}: {tausender(n)}"
                  for i, (z, n) in enumerate(s["listen"].get(art, []), 1)]
        return [f"\n{titel}", *zeilen] if zeilen else []

    jahr, monat, tag = s["tag"].split("-")
    return "\n".join([
        f"📊 diegrillbibel.de am {tag}.{monat}.{jahr}",
        f"Besuche: {tausender(summe('besuch', 'tag'))}", f"Seitenaufrufe: {tausender(summe('seite', 'tag'))}",
        f"Klicks auf Partnerlinks: {tausender(summe('shop', 'tag'))}",
        *liste("Woher?", "besuch", HERKUNFT), *liste("Meistgesehen", "seite", {"start": "Startseite"}),
        *liste("Shop-Klicks", "shop"),
        f"\nLetzte 7 Tage: {tausender(summe('besuch', 'woche'))} Besuche",
        f"Seit dem Start: {tausender(summe('besuch', 'gesamt'))} Besuche",
    ])


def main():
    kopf = ausweis()
    for versuch in range(4):  # Supabase meldet gelegentlich kurz "JWT issued at future" (Uhrenversatz)
        r = requests.get(FUNKTION, headers=kopf, timeout=60)
        if r.status_code < 500:
            break
        time.sleep(5 * (versuch + 1))
    if not r.ok:
        sys.exit(f"Einsendungen nicht abrufbar: HTTP {r.status_code}")
    neu = r.json()
    fertig = {"rezept": [x["id"] for x in neu["rezepte"] if telegram(
                  "sendMessage", {"text": rezept_text(x), "disable_web_page_preview": False})],
              "foto": [x["id"] for x in neu["fotos"] if melde_foto(x)]}
    zahlen = neu.get("statistik")
    if zahlen and not zahlen["summen"]:  # vor dem ersten gezaehlten Besuch
        zahlen = None
    if zahlen:
        fertig["statistik"] = [zahlen["id"]] if telegram("sendMessage", {"text": statistik_text(zahlen)}) else []
    gemeldet, offen = sum(map(len, fertig.values())), len(neu["rezepte"]) + len(neu["fotos"]) + bool(zahlen)
    if gemeldet:
        requests.post(FUNKTION, headers=kopf, json=fertig, timeout=60).raise_for_status()
    print(f"{gemeldet} von {offen} neuen Meldungen gesendet.")
    if gemeldet < offen:
        sys.exit("Telegram hat nicht alle Nachrichten angenommen, naechster Versuch beim naechsten Lauf.")


if __name__ == "__main__":
    main()
