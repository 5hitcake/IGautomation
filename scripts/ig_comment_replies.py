"""Antwortet automatisch auf neue Kommentare unter eigenen Instagram-Posts.

  @power_of.christ  Segenswunsch (viele Varianten); bei Gebetsanliegen ein Gebets-Zuspruch.
                    Klingt ein Kommentar nach einer Krise, wird NICHT automatisch geantwortet:
                    Telegram-Nachricht mit Antwortvorschlag und Telefonseelsorge.
  Grillbibel        Dank bzw. bei Fragen Verweis aufs ganze Rezept; unter alten Kaufkraft-Posts werden
                    Quiz-Tipps (A/B/C) weiter aufgeloest ("Richtig!" / "Knapp daneben, richtig war B"),
                    sonst eine freundliche Antwort mit Gegenfrage.
  @people.that...   Alters-Tipps werden aufgeloest ("So close! Haja is 55"), Markierungen von
                    Doppelgaengern bekommen eine Antwort, sonst ein Dank (englisch).

Beantwortet werden nur Kommentare der letzten MAX_AGE_DAYS Tage, die noch keine Antwort des
eigenen Accounts haben (der Zustand steht also in Instagram selbst, keine eigene Datei noetig).
Spam (Links, "DM", "promo" ...) wird uebersprungen. Pro Lauf hoechstens MAX_REPLIES je Account.

Umgebung: POWEROFCHRIST_ACCESS_TOKEN, WOE_ACCOUNT_TOKEN, PTNE_API_TOKEN, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID.
Die Tokens brauchen die Berechtigung instagram_business_manage_comments.

  python ig_comment_replies.py --check   (nur lesen und zeigen, was geantwortet wuerde)
  python ig_comment_replies.py           (antworten)
"""
import argparse
import hashlib
import json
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


GRILL_FRAGE = ["Das ganze Rezept mit allen Mengen, Zeiten und Tipps findest du über den Link in der Bio 🔥",
               "Schau mal über den Link in der Bio, da steht das Rezept Schritt für Schritt 📖",
               "Alle Details zum Rezept gibt’s über den Link in der Bio 🙌"]
GRILL_DANKE = ["Danke dir! 🔥 Was kommt bei dir als Nächstes auf den Rost?",
               "Freut uns! 🙌 Wenn du es nachgrillst, zeig uns dein Ergebnis über den Link in der Bio.",
               "Danke! 😄 Hast du auch ein Lieblingsrezept? Reich es gern über den Link in der Bio ein.",
               "Danke für deinen Kommentar! 🔥 Gas oder Kohle, was ist dein Team?"]


def reply_grillbibel(comment, media):
    if quiz_solution(media.get("caption", "")):
        return reply_kaufkraft(comment, media)  # alter Beitrag aus Kaufkraft-Zeiten
    pool = GRILL_FRAGE if "?" in comment.get("text", "") else GRILL_DANKE
    return "reply", pick(pool, comment["id"])


PEOPLE_EXACT = ["Spot on! 🎯 {name} is {age}.", "Wow, exactly right! {name} is {age} 👏",
                "Nailed it! 🎯 {age} it is."]
PEOPLE_CLOSE = ["So close! 👀 {name} is {age}.", "Almost! {name} is {age} 😄", "Very close – {age}! 👌"]
PEOPLE_OFF = ["Not quite 😉 {name} is {age}.", "Good guess, but {name} is {age} 👀",
              "Haha, {name} is actually {age} 😄"]
PEOPLE_TAG = ["Haha, do they really look alike? 😄", "Now we need a side-by-side 👀",
              "No way 😮 Tell us, do they really look the same?"]
PEOPLE_OTHER = ["Thanks for watching! 🙌 How old would you guess?",
                "Glad you like it! Who does {name} remind you of? 👀",
                "Thank you! A new face every day 🙌"]


def people_answer(caption):
    """(Name, Alter) aus der People-Caption ('Person No. 0099 · "Haja"' + '⬇️ Age ⬇️\n55'
    oder altes Format 'Person No. 0099 · "Haja", 55')."""
    c = caption or ""
    name = re.search(r'Person No\. \d+ · "([^"]+)"', c)
    age = re.search(r"⬇️ Age ⬇️\s*\n\s*(\d{1,3})", c) or re.search(r'Person No\. \d+ · "[^"]+", (\d{1,3})', c)
    if not name or not age:
        return None
    return name.group(1), int(age.group(1))


def age_guess(text):
    """'30', 'I'd say 45 👀', '40s?' -> Zahl; laengere Texte oder mehrere Zahlen -> None."""
    t = text.strip()
    if len(t) > 40:
        return None
    nums = re.findall(r"(?<!\d)(\d{1,2})(?!\d)", t)
    return int(nums[0]) if len(nums) == 1 and 10 <= int(nums[0]) <= 99 else None


PARTY_NAMES = ["LUMI", "NYX", "TAY", "REX"]
PARTY_LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "party_posted_log.json")
PARTY_RIGHT = ["🏆 Called it! {winner} won Episode #{ep}. Nice one!",
               "Yes! 🎯 {winner} took the trophy. You know your players 👀",
               "Spot on! {winner} wins 🏆 Who's your pick for tomorrow?"]
PARTY_WRONG = ["So close! {guess} came {place}, {winner} took the trophy 🏆 Try again tomorrow!",
               "Not this time 😅 {winner} won, {guess} finished {place}. New game tomorrow!",
               "Ouch! {guess} ended up {place}. {winner} was unstoppable 🏆"]
PARTY_OTHER = ["Thanks for watching! 🕹️ Who's your favorite: Lumi, Nyx, Tay or Rex?",
               "Glad you like it! 🎮 New game every day, follow so you don't miss it.",
               "Thank you! 🙌 Which game should we play next?"]
PLACES = ["1st", "2nd", "3rd", "4th"]


def party_guess(text):
    """'3', 'Tay!', 'I think 2 🔥' -> Index 0-3; nichts Eindeutiges -> None."""
    t = text.strip().upper()
    if len(t) > 40:
        return None
    hits = {int(n) - 1 for n in re.findall(r"(?<!\d)([1-4])(?!\d)", t)}
    hits |= {i for i, n in enumerate(PARTY_NAMES) if re.search(rf"\b{n}\b", t)}
    return hits.pop() if len(hits) == 1 else None


def reply_party(comment, media, log=None):
    ep = re.search(r"Episode #(\d+)", media.get("caption", "") or "")
    if log is None:
        try:
            with open(PARTY_LOG, encoding="utf-8") as fh:
                log = json.load(fh)
        except (OSError, ValueError):
            log = []
    entry = next((e for e in log if ep and e.get("episode") == int(ep.group(1))), None)
    guess = party_guess(comment.get("text", ""))
    if entry and guess is not None:
        name = PARTY_NAMES[guess]
        if name == entry["winner"]:
            return "reply", pick(PARTY_RIGHT, comment["id"]).format(winner=entry["winner"].title(),
                                                                    ep=entry["episode"])
        place = PLACES[entry["ranking"].index(name)] if name in entry["ranking"] else "behind"
        return "reply", pick(PARTY_WRONG, comment["id"]).format(winner=entry["winner"].title(),
                                                                guess=name.title(), place=place)
    return "reply", pick(PARTY_OTHER, comment["id"])


def reply_people(comment, media):
    if re.search(r"Episode #\d+", media.get("caption", "") or ""):
        return reply_party(comment, media)  # ARCADE RIVALS (ab 28.12.2026 auf derselben Seite)
    text = comment.get("text", "")
    ans = people_answer(media.get("caption", ""))
    guess = age_guess(text)
    if ans and guess:
        name, age = ans
        pool = PEOPLE_EXACT if guess == age else PEOPLE_CLOSE if abs(guess - age) <= 3 else PEOPLE_OFF
        return "reply", pick(pool, comment["id"]).format(name=name, age=age)
    if "@" in text:
        return "reply", pick(PEOPLE_TAG, comment["id"])
    name = ans[0] if ans else "this person"
    return "reply", pick(PEOPLE_OTHER, comment["id"]).format(name=name)


ACCOUNTS = [
    ("poc", "@power_of.christ", "POWEROFCHRIST_ACCESS_TOKEN", reply_poc),
    ("grillbibel", "Grillbibel", "WOE_ACCOUNT_TOKEN", reply_grillbibel),
    ("people", "@people.that.dont.exist", "PTNE_API_TOKEN", reply_people),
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
