"""Abendliche Telegram-Nachricht: wie viele echte Spieler heute auf ARCADE RIVALS gespielt haben.

python scripts/party/daily_stats.py [--day JJJJ-MM-TT] [--base URL] [--dry]
"""
import argparse
import datetime
import os
from zoneinfo import ZoneInfo

import requests

BASE = "https://arcade-rivals.5hitcake92.workers.dev"
LABELS = {"instagram": "Instagram", "tiktok": "TikTok", "reddit": "Reddit", "itch": "itch.io",
          "party": "Party-Link", "challenge": "Challenge-Link", "whatsapp": "WhatsApp",
          "facebook": "Facebook",
          "search": "Suche", "direct": "direkt/Kurzlink", "unknown": "unbekannt (vor dem Zählen)"}
GOAL = 20  # ab so vielen echten Spielern am Tag postet die Mitternachts-Story die Top 10


def message(d):
    n = d.get("players", 0)
    lines = [f"🕹️ ARCADE RIVALS heute ({d['day']}, {d.get('title', '?')})",
             f"👤 {n} echte Spieler, davon {d.get('fresh', 0)} neu",
             f"🎮 {d.get('rounds', 0)} Runden, {d.get('together', 0)} davon mit mehreren echten Spielern"]
    src = d.get("sources") or {}
    if src:
        lines.append("🧭 Neu über: " + " · ".join(f"{LABELS.get(k, k)} {v}" for k, v in src.items()))
    status = "erreicht, kommt heute Nacht um 00:22 ✅" if n >= GOAL else f"noch {GOAL - n} Spieler bis dahin"
    lines.append(f"🏆 Top-10-Story: ab {GOAL} Spielern – {status}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=datetime.datetime.now(ZoneInfo("Europe/Berlin")).date().isoformat())
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--dry", action="store_true", help="nur ausgeben, nichts senden")
    args = ap.parse_args()
    d = requests.get(f"{args.base}/api/daily", params={"day": args.day}, timeout=30).json()
    text = message(d)
    print(text)
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if args.dry or not token or not chat:
        return
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": text}, timeout=30)
    r.raise_for_status()


if __name__ == "__main__":
    main()
