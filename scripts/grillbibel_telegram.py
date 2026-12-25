"""Nachrichten der Grillbibel per Telegram: eigener Bot, sonst der allgemeine.

Secrets: GRILLBIBEL_TELEGRAM_BOT_TOKEN (neuer Bot von @BotFather, dort einmal auf Start tippen),
Ersatz TELEGRAM_BOT_TOKEN; TELEGRAM_CHAT_ID (gilt fuer alle Bots desselben Telegram-Kontos).

  python scripts/grillbibel_telegram.py gepostet   Bestaetigung nach dem Instagram-Post
  python scripts/grillbibel_telegram.py fehler     Hinweis, wenn ein geplanter Post scheitert
  python scripts/grillbibel_telegram.py tiktok     Entwurf liegt bereit, Text zum Kopieren
"""
import html
import json
import os
import sys

import requests


def telegram(methode, daten, dateien=None):
    bot = (os.environ.get("GRILLBIBEL_TELEGRAM_BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot or not chat:
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{bot}/{methode}", timeout=180,
                          **({"data": {"chat_id": chat, **daten}, "files": dateien} if dateien else
                             {"json": {"chat_id": chat, **daten}}))
    except requests.RequestException:
        return False  # keine Fehlermeldung ausgeben, darin stuende der Bot-Token
    if not r.ok:
        print(f"::warning::Telegram lehnt ab (HTTP {r.status_code}). Beim Grillbibel-Bot schon auf Start getippt?")
    return r.ok


def video(pfad, text):
    """Schickt ein Video (Bots duerfen hoechstens 50 MB)."""
    with open(pfad, "rb") as f:
        return telegram("sendVideo", {"caption": text, "width": 1080, "height": 1920, "supports_streaming": "true"},
                        {"video": ("reel.mp4", f, "video/mp4")})


def text_fuer(art, post):
    if art == "gepostet":
        was = "Reel" if post["art"] == "reel" else "Wischbeitrag"
        story = " und in der Story" if os.environ.get("STORY", "success") == "success" else ". Story hat nicht geklappt ⚠️"
        return f"✅ {post['name']}: {was} ist auf Instagram{story}"
    return (f"🎵 TikTok-Entwurf liegt bereit: {post['name']}\nIn der TikTok-App unter Posteingang öffnen, Text aus der "
            "nächsten Nachricht einfügen, unter „Mehr Optionen“ „KI-generierte Inhalte“ einschalten und posten.")


def kopierfeld(text):
    """Eigene Nachricht, die nur aus dem Text besteht: antippen kopiert genau ihn."""
    return {"text": f"<code>{html.escape(text, quote=False)}</code>", "parse_mode": "HTML"}


if __name__ == "__main__":
    if sys.argv[1] == "fehler":
        was = "Reel" if os.environ.get("ART") == "reel" else "Wischbeitrag"
        telegram("sendMessage", {"text": f"⚠️ Grillbibel: Das {was} von heute hat beim ersten Versuch nicht geklappt."
                                 .replace("Das Wisch", "Der Wisch")})
        sys.exit()
    with open(os.path.join(os.path.dirname(__file__), "..", "out_grillbibel", "next_post.json"), encoding="utf-8") as datei:
        inhalt = json.load(datei)
    ok = telegram("sendMessage", {"text": text_fuer(sys.argv[1], inhalt)})
    if ok and sys.argv[1] == "tiktok":
        ok = telegram("sendMessage", kopierfeld(inhalt["tiktok_caption"]))
    print("gesendet" if ok else "nicht gesendet")
