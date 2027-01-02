"""Abendliche Telegram-Nachricht: wie viele echte Spieler heute auf ARCADE RIVALS gespielt haben.

python scripts/party/daily_stats.py [--day JJJJ-MM-TT] [--base URL] [--dry]
"""
import argparse
import datetime
import json
import os
from zoneinfo import ZoneInfo

import requests

BASE = "https://arcade-rivals.5hitcake92.workers.dev"
LABELS = {"instagram": "Instagram", "tiktok": "TikTok", "reddit": "Reddit", "itch": "itch.io",
          "party": "Party-Link", "challenge": "Challenge-Link", "whatsapp": "WhatsApp",
          "facebook": "Facebook", "ig-ad": "Instagram-Werbung", "tt-ad": "TikTok-Werbung",
          "search": "Suche", "direct": "direkt/Kurzlink", "unknown": "unbekannt (vor dem Zählen)"}
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
ITCH_STATE = os.path.join(ROOT, "arcade_itch_stats.json")  # Summen vom Vortag (itch.io liefert nur Summen)
ITCH_FIELDS = ("views_count", "downloads_count", "purchases_count")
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


def itch_totals(key, http=requests):
    """Gesamtzahlen der ARCADE-RIVALS-Seite auf itch.io (oder None)."""
    r = http.get("https://itch.io/api/1/key/my-games", headers={"Authorization": f"Bearer {key}"}, timeout=30)
    r.raise_for_status()
    games = r.json().get("games") or []
    game = next((g for g in games if "arcade-rivals" in (g.get("url") or "")), games[0] if games else None)
    if not game:
        return None
    print("itch.io-Felder:", ", ".join(sorted(k for k, v in game.items() if isinstance(v, (int, float)))))
    return {f: int(game.get(f) or 0) for f in ITCH_FIELDS}


def itch_line(totals, state, day):
    """Zuwachs gegenueber dem letzten frueheren Tag; speichert den heutigen Stand in state["days"]."""
    days = state.setdefault("days", {})
    earlier = sorted(k for k in days if k < day)
    days[day] = totals
    for k in sorted(days)[:-30]:  # nur die letzten 30 Tage behalten
        del days[k]
    if not earlier:
        return f"📈 itch.io: {totals['views_count']} Seitenaufrufe insgesamt (ab morgen mit Tageszahl)"
    prev = days.get(earlier[-1]) or {}
    views = totals["views_count"] - prev.get("views_count", 0)
    plays = totals["downloads_count"] - prev.get("downloads_count", 0)
    extra = f", {plays} Downloads/Starts" if plays else ""
    return f"📈 itch.io heute: {views} Seitenaufrufe{extra} (insgesamt {totals['views_count']})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=datetime.datetime.now(ZoneInfo("Europe/Berlin")).date().isoformat())
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--dry", action="store_true", help="nur ausgeben, nichts senden")
    args = ap.parse_args()
    d = requests.get(f"{args.base}/api/daily", params={"day": args.day}, timeout=30).json()
    text = message(d)
    key = os.environ.get("ITCH_API_KEY", "").strip()
    if key:
        try:
            totals = itch_totals(key)
            if totals:
                state = json.load(open(ITCH_STATE, encoding="utf-8")) if os.path.exists(ITCH_STATE) else {}
                line = itch_line(totals, state, args.day)
                text = text.replace("\n🏆", f"\n{line}\n🏆")
                if not args.dry:
                    with open(ITCH_STATE, "w", encoding="utf-8") as fh:
                        json.dump(state, fh, indent=2)
        except (requests.RequestException, ValueError) as e:
            print(f"itch.io nicht erreichbar: {type(e).__name__}")
    print(text)
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if args.dry or not token or not chat:
        return
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": text}, timeout=30)
    r.raise_for_status()


if __name__ == "__main__":
    main()
