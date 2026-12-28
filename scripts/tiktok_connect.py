"""TikTok-Konto vom Handy aus verbinden (ohne PC), ueber GitHub Actions + Telegram.

Schritt 1  python scripts/tiktok_connect.py --link
           Schickt den TikTok-Anmeldelink per Telegram.
Schritt 2  python scripts/tiktok_connect.py --address "<Adresse nach der Weiterleitung>" --secret NAME
           Tauscht den Code gegen den Refresh-Token und speichert ihn als GitHub-Secret.
Der Token wird nie ausgegeben.
"""
import argparse
import os
import sys
import urllib.parse

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from refresh_tokens import save_secret  # noqa: E402
from tiktok_auth import AUTH_URL, DEFAULT_REDIRECT, DEFAULT_SCOPES, TOKEN_URL  # noqa: E402

ALLOWED = {"ARCADE_TIKTOK_REFRESH_TOKEN", "HORROR_TIKTOK_REFRESH_TOKEN", "MYSTERY_TIKTOK_REFRESH_TOKEN",
           "KAUFKRAFT_TIKTOK_REFRESH_TOKEN"}


def telegram(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": text, "disable_web_page_preview": "true"}, timeout=30)


def auth_link(client_key):
    return AUTH_URL + "?" + urllib.parse.urlencode({
        "client_key": client_key, "scope": DEFAULT_SCOPES, "response_type": "code",
        "redirect_uri": DEFAULT_REDIRECT, "state": "connect"})


def code_from(address):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(address.strip()).query)
    if "code" not in q:
        raise SystemExit(f"Kein Code in der Adresse: {q.get('error_description') or 'leer'}")
    return q["code"][0]


def display_name(access_token):
    r = requests.get("https://open.tiktokapis.com/v2/user/info/", params={"fields": "display_name"},
                     headers={"Authorization": f"Bearer {access_token}"}, timeout=30)
    return ((r.json().get("data") or {}).get("user") or {}).get("display_name", "?")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--link", action="store_true")
    ap.add_argument("--address", default="")
    ap.add_argument("--secret", default="ARCADE_TIKTOK_REFRESH_TOKEN")
    args = ap.parse_args()
    key, secret = os.environ["TIKTOK_CLIENT_KEY"].strip(), os.environ["TIKTOK_CLIENT_SECRET"].strip()
    if args.link:
        telegram("🔑 TikTok verbinden, Schritt 1:\n1. Link unten öffnen (im Browser, in dem du mit dem "
                 "richtigen TikTok-Konto eingeloggt bist, oder dort einloggen) und zustimmen.\n"
                 "2. Auf der Seite danach 'Copy' tippen.\n"
                 "3. In GitHub den Workflow 'TikTok verbinden' nochmal starten: Schritt 2 wählen und die "
                 "kopierte Adresse einfügen. Bitte innerhalb weniger Minuten, der Code läuft schnell ab.")
        telegram(auth_link(key))
        print("Link per Telegram verschickt.")
        return
    if args.secret not in ALLOWED:
        raise SystemExit(f"Unbekanntes Secret {args.secret}")
    resp = requests.post(TOKEN_URL, data={
        "client_key": key, "client_secret": secret, "code": code_from(args.address),
        "grant_type": "authorization_code", "redirect_uri": DEFAULT_REDIRECT},
        headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30)
    data = resp.json()
    if "refresh_token" not in data:
        msg = data.get("error_description") or data.get("error") or "unbekannt"
        telegram(f"⚠️ TikTok verbinden fehlgeschlagen: {msg}. Bitte mit Schritt 1 neu anfangen.")
        raise SystemExit(f"Fehler von TikTok: {msg}")
    print(f"::add-mask::{data['refresh_token']}")
    name = display_name(data["access_token"])
    ok, text = save_secret(args.secret, data["refresh_token"])
    days = int(data.get("refresh_expires_in", 0)) // 86400
    telegram(f"✅ TikTok '{name}' verbunden und als {args.secret} gespeichert (gültig {days} Tage, "
             "wird automatisch verlängert)." if ok else f"⚠️ Token geholt, aber nicht gespeichert: {text}")
    if not ok:
        raise SystemExit(text)
    print(f"Konto {name}: {text}")


if __name__ == "__main__":
    main()
