"""Nachrichten der Grillbibel per Telegram: eigener Bot, sonst der allgemeine.

Secrets: GRILLBIBEL_TELEGRAM_BOT_TOKEN (neuer Bot von @BotFather, dort einmal auf Start tippen),
Ersatz TELEGRAM_BOT_TOKEN; TELEGRAM_CHAT_ID (gilt fuer alle Bots desselben Telegram-Kontos).

  python scripts/grillbibel_telegram.py gepostet   Bestaetigung nach dem Instagram-Post
  python scripts/grillbibel_telegram.py tiktok     Entwurf liegt bereit, Text zum Kopieren
"""
import json
import os
import sys

import requests


def telegram(methode, daten):
    bot = (os.environ.get("GRILLBIBEL_TELEGRAM_BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot or not chat:
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{bot}/{methode}", json={"chat_id": chat, **daten}, timeout=60)
    except requests.RequestException:
        return False  # keine Fehlermeldung ausgeben, darin stuende der Bot-Token
    if not r.ok:
        print(f"::warning::Telegram lehnt ab (HTTP {r.status_code}). Beim Grillbibel-Bot schon auf Start getippt?")
    return r.ok


def text_fuer(art, post):
    if art == "gepostet":
        was = "Reel" if post["art"] == "reel" else "Wischbeitrag"
        story = " und in der Story" if os.environ.get("STORY", "success") == "success" else ". Story hat nicht geklappt ⚠️"
        return f"✅ {post['name']}: {was} ist auf Instagram{story}"
    return (f"🎵 TikTok-Entwurf liegt bereit: {post['name']}\nIn der TikTok-App unter Posteingang öffnen, Text einfügen, "
            f"unter „Mehr Optionen“ „KI-generierte Inhalte“ einschalten und posten.\n\nText zum Kopieren:\n\n{post['tiktok_caption']}")


if __name__ == "__main__":
    with open(os.path.join(os.path.dirname(__file__), "..", "out_grillbibel", "next_post.json"), encoding="utf-8") as datei:
        inhalt = json.load(datei)
    print("gesendet" if telegram("sendMessage", {"text": text_fuer(sys.argv[1], inhalt)}) else "nicht gesendet")
