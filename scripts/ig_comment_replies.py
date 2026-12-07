"""Antwortet automatisch auf neue Kommentare unter eigenen Instagram-Posts.

  @power_of.christ  Segenswunsch (viele Varianten); bei Gebetsanliegen ein Gebets-Zuspruch.
                    Klingt ein Kommentar nach einer Krise, wird NICHT automatisch geantwortet:
                    Telegram-Nachricht mit Antwortvorschlag und Telefonseelsorge.
  @kaufkraft.check  Quiz-Tipps (A/B/C) werden aufgeloest ("Richtig!" / "Knapp daneben, richtig war B"),
                    sonst eine freundliche Antwort mit Gegenfrage.

Beantwortet werden nur Kommentare der letzten MAX_AGE_DAYS Tage, die noch keine Antwort des
eigenen Accounts haben (der Zustand steht also in Instagram selbst, keine eigene Datei noetig).
Spam (Links, "DM", "promo" ...) wird uebersprungen. Pro Lauf hoechstens MAX_REPLIES je Account.

Umgebung: POWEROFCHRIST_ACCESS_TOKEN, WOE_ACCOUNT_TOKEN, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID.
Die Tokens brauchen die Berechtigung instagram_business_manage_comments.

  python ig_comment_replies.py --check   (nur lesen und zeigen, was geantwortet wuerde)
  python ig_comment_replies.py           (antworten)
"""
import argparse
import hashlib
import os
import re
from datetime import datetime, timedelta, timezone

import requests

GRAPH = "https://graph.instagram.com/v21.0"
MAX_AGE_DAYS = 7
MAX_REPLIES = 25
ALERT_WINDOW_HOURS = 6  # Krisen-Kommentare nur einmal melden (Lauf alle 2-3 Std.)

SPAM = re.compile(r"https?://|www\.|\bdm\b|promo|collab|follow back|check my|💰|crypto|bitcoin", re.I)
CRISIS = re.compile(
    r"nicht mehr leben|will nicht mehr|umbringen|selbstmord|suizid|mich (zu )?töten|sterben will|"
    r"keinen sinn mehr|ritze mich|kill myself|suicide|want to die", re.I)
PRAYER = re.compile(r"\bbete|gebet|bitte (um|für)|betet|krank|operation|sorge|angst|trauer|verloren", re.I)

BLESSINGS = [
    "Gott segne dich und deinen Tag 🕊️",
    "Schön, dass dich das heute erreicht hat. Er sieht dich 🙏",
    "Amen! Sei reich gesegnet 💛",
    "Möge sein Frieden dich heute begleiten ✨",
    "Danke, dass du hier bist. Gott behüte dich 🙏",
    "Er ist treu, auch heute. Bleib gesegnet 🕊️",
    "Wie schön! Gottes Segen für dich und deine Lieben 💛",
    "Amen 🙏 Möge er dich stärken, wo du es gerade brauchst",
    "Danke fürs Teilen! Sei behütet ✨",
    "Gott ist mit dir, heute und alle Tage 🕊️",
]
PRAYER_REPLIES = [
    "Wir beten für dich und dein Anliegen 🙏 Gott ist dir nah.",
    "Danke, dass du es uns anvertraust. Wir nehmen dich heute ins Gebet 🕊️",
    "Du bist nicht allein, wir beten mit dir 🙏 Möge er dir Kraft und Frieden schenken.",
    "Wir tragen dein Anliegen heute Abend im Gebet vor Gott 💛",
]
KAUFKRAFT_RIGHT = ["Richtig! 🎉 Respekt, das wissen die wenigsten.", "Volltreffer! 🎯 Gutes Gedächtnis!",
                   "Richtig getippt! 💪 Morgen kommt das nächste Quiz."]
KAUFKRAFT_WRONG = ["Knapp daneben 😉 Richtig war {right}. Morgen klappt's!",
                   "Leider nicht, richtig war {right} 😅 Hättest du gedacht, dass es so billig war?",
                   "Fast! Richtig war {right}. Beim nächsten Quiz bestimmt 🍀"]
KAUFKRAFT_OTHER = ["Danke für deinen Kommentar! Was hast du damals dafür bezahlt? 👀",
                   "Spannend! Weißt du noch, wie teuer das früher war? 💶",
                   "Danke! Welches Produkt sollen wir als Nächstes checken? 👇"]

PRICE_RE = re.compile(r"(\d+(?:\.\d{3})*,\d{2}) €")


def pick(options, key):
    return options[int(hashlib.md5(key.encode()).hexdigest(), 16) % len(options)]


def quiz_solution(caption):
    """Richtiger Buchstabe aus der Quiz-Caption ('A) 3,88 €   B) ...' und '2001: 5,79 €')."""
    opts = re.findall(r"\b([ABC])\) (\d+(?:\.\d{3})*,\d{2}) €", caption or "")
    real = re.search(r"^2001: (\d+(?:\.\d{3})*,\d{2}) €", caption or "", re.M)
    if len(opts) != 3 or not real:
        return None
    for letter, price in opts:
        if price == real.group(1):
            return letter
    return None


def quiz_guess(text):
    """'B', 'b!', 'Ich sag C 😅' -> Buchstabe; laengere Saetze mit Artikel 'a' werden ignoriert."""
    t = text.strip()
    if len(t) > 30:
        return None
    letters = {m.upper() for m in re.findall(r"(?<![A-Za-zÄÖÜäöüß])([ABCabc])(?![A-Za-zÄÖÜäöüß])", t)}
    return letters.pop() if len(letters) == 1 else None


def reply_poc(comment, media):
    text = comment.get("text", "")
    if CRISIS.search(text):
        return "ALERT", None
    if PRAYER.search(text):
        return "reply", pick(PRAYER_REPLIES, comment["id"])
    return "reply", pick(BLESSINGS, comment["id"])


def reply_kaufkraft(comment, media):
    right = quiz_solution(media.get("caption", ""))
    guess = quiz_guess(comment.get("text", ""))
    if right and guess:
        if guess == right:
            return "reply", pick(KAUFKRAFT_RIGHT, comment["id"])
        return "reply", pick(KAUFKRAFT_WRONG, comment["id"]).format(right=right)
    return "reply", pick(KAUFKRAFT_OTHER, comment["id"])


ACCOUNTS = [
    ("poc", "@power_of.christ", "POWEROFCHRIST_ACCESS_TOKEN", reply_poc),
    ("kaufkraft", "@kaufkraft.check", "WOE_ACCOUNT_TOKEN", reply_kaufkraft),
]


class Graph:
    def __init__(self, token, http=requests):
        self.token, self.http = token, http

    def get(self, path, **params):
        url = path if path.startswith("https://") else f"{GRAPH}/{path}"
        data = self.http.get(url, params=params, headers={"Authorization": f"Bearer {self.token}"},
                             timeout=30).json()
        if "error" in data:
            raise RuntimeError(f"{data['error'].get('message', '?')} (code {data['error'].get('code')})")
        return data

    def reply(self, comment_id, message):
        resp = self.http.post(f"{GRAPH}/{comment_id}/replies", data={"message": message},
                              headers={"Authorization": f"Bearer {self.token}"}, timeout=30)
        data = resp.json()
        if "error" in data:
            raise RuntimeError(f"{data['error'].get('message', '?')} (code {data['error'].get('code')})")
        return data


def pending_comments(g, me, since):
    """(media, comment) fuer alle Kommentare seit 'since' ohne Antwort des eigenen Accounts."""
    media = g.get("me/media", fields="id,caption,timestamp,comments_count", limit=30).get("data", [])
    out = []
    for m in media:
        if datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") < since or not m.get("comments_count"):
            continue
        comments = g.get(f"{m['id']}/comments", fields="id,text,username,timestamp,replies{username}",
                         limit=50).get("data", [])
        for c in comments:
            ts = datetime.strptime(c["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
            if ts < since or c.get("username") == me:
                continue
            if any(r.get("username") == me for r in (c.get("replies") or {}).get("data", [])):
                continue
            out.append((m, c, ts))
    return out


def send_telegram(text):
    bot, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if bot and chat:
        requests.post(f"https://api.telegram.org/bot{bot}/sendMessage", json={"chat_id": chat, "text": text},
                      timeout=30)


def run(check=False, now=None):
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=MAX_AGE_DAYS)
    for slug, label, secret, handler in ACCOUNTS:
        token = os.environ.get(secret, "").strip()
        if not token:
            print(f"{label}: kein Token ({secret})")
            continue
        g = Graph(token)
        try:
            me = g.get("me", fields="username")["username"]
            todo = pending_comments(g, me, since)
        except RuntimeError as exc:
            print(f"⚠️ {label}: Kommentare nicht lesbar - {exc}")
            continue
        print(f"{label}: {len(todo)} unbeantwortete Kommentare")
        done = 0
        for media, c, ts in todo:
            text = c.get("text", "")
            if SPAM.search(text):
                print(f"  übersprungen (Spam?): {text[:60]!r}")
                continue
            action, msg = handler(c, media)
            if action == "ALERT":
                if now - ts <= timedelta(hours=ALERT_WINDOW_HOURS) and not check:
                    send_telegram(
                        f"⚠️ {label}: Ein Kommentar klingt nach einer Krise, keine automatische Antwort.\n\n"
                        f"@{c.get('username')}: „{text[:300]}“\n\nVorschlag (privat antworten):\n"
                        "Danke, dass du dich anvertraust. Bitte ruf heute noch die Telefonseelsorge an, "
                        "kostenlos und rund um die Uhr: 0800 111 0 111 oder 0800 111 0 222. "
                        "Da hört dir jemand zu. Wir beten für dich 🙏")
                print(f"  ⚠️ Krise erkannt, nur Telegram: {text[:60]!r}")
                continue
            if done >= MAX_REPLIES:
                break
            print(f"  {'[Test] ' if check else ''}@{c.get('username')}: {text[:50]!r} -> {msg!r}")
            if not check:
                try:
                    g.reply(c["id"], msg)
                    done += 1
                except RuntimeError as exc:
                    print(f"  ⚠️ Antwort fehlgeschlagen: {exc}")
                    break


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="nur lesen, nichts antworten")
    args = parser.parse_args()
    run(check=args.check)


if __name__ == "__main__":
    main()
