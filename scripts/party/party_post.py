"""Taegliches ARCADE-RIVALS-Reel: rendern, per Telegram freigeben, spaeter posten.

Zwei Laeufe pro Tag (gestartet vom Cloudflare-Worker):
  Freigabe  (11:22 UTC): Spiel des Tages (deutsche Zeit, Mo Block Stack ... So Lava Climb) mit fair
            ausgelostem Sieger rendern und als Video an den eigenen Telegram-Chat schicken:
            ✅ Posten · 🔄 Neue Runde (neuer Sieger, neuer Verlauf) · ❌ Heute nicht
            Keine Reaktion bis 12:45 UTC -> gilt als freigegeben. Das freigegebene Reel kommt in die
            Warteschlange (assets/party_generated/next_post.json, Video auf dem Branch party-media).
            Das Fenster liegt bewusst zwischen den Telegram-Fenstern der anderen Seiten.
  Post      (18:22 deutsche Zeit): publish.py postet die Warteschlange, gleich danach die Story
            (Intro + Titel + "WHO WINS?"-Karte, scripts/party/story.py), dann --mark-posted.

Nur Klicks aus TELEGRAM_CHAT_ID zaehlen. Ohne TELEGRAM_BOT_TOKEN wird ohne Rueckfrage freigegeben.

  python scripts/party/party_post.py --until 12:45          (Freigabe bis HH:MM UTC)
  python scripts/party/party_post.py --wait-minutes 15      (z. B. fuer manuelle Laeufe)
  python scripts/party/party_post.py --check-queue          (queued=true, wenn heute etwas bereitliegt)
  python scripts/party/party_post.py --mark-posted          (nach erfolgreichem Post: Log + Status)
  python scripts/party/party_post.py --notify "Text"
"""
import argparse
import json
import os
import random
import secrets
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT_DIR = os.path.join(ROOT, "assets", "party_generated")
LOG_PATH = os.path.join(ROOT, "party_posted_log.json")
BERLIN = ZoneInfo("Europe/Berlin")
MEDIA_BRANCH = "party-media"
MAX_REROLLS = 2
POLL_TIMEOUT = 50
THUMB_MS = 3700  # Titelbild: Intro mit allen vier Figuren und "WHO WINS?"

sys.path.insert(0, HERE)
from make_reel import WEEK, load  # noqa: E402

EMOJI = {"LUMI": "💗", "NYX": "💜", "TAY": "💙", "REX": "❤️"}
TAGS = ("#pixelart #arcade #minigames #retrogaming #8bit #pixelgame #gaming #whowins "
        "#arcadegames #indiegame")


def game_of_day(day=None):
    d = day or datetime.now(BERLIN).date()
    return WEEK[d.weekday()]


def load_log():
    if os.path.exists(LOG_PATH):
        with open(LOG_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    return []


def caption_for(name, episode):
    game = load(name)
    nxt = load(WEEK[(WEEK.index(name) + 1) % 7])
    players = "   ".join(f"{i + 1} {n} {EMOJI[n]}" for i, n in enumerate(["LUMI", "NYX", "TAY", "REX"]))
    return (
        f"🎮 GAME {game.NO} · {game.NAME.title()}  |  Episode #{episode}\n\n"
        "Who wins this round? Comment 1, 2, 3 or 4 before the game starts 👇\n\n"
        f"{players}\n\n"
        f"Rule: {game.RULE.capitalize().replace(' - ', ' – ')}\n\n"
        f"🕹️ Think you can beat {random.choice(['Lumi', 'Nyx', 'Tay', 'Rex'])}? "
        f"Play {game.NAME.title()} online today – free, no signup, link in bio 🔗\n\n"
        f"A new game every day. Tomorrow: {nxt.NAME.title()} – follow so you don't miss it 🕹️\n\n"
        "Original characters. Every player gets the same skills, the winner is drawn at random "
        "and the game decides the rest.\n\n"
        f".\n.\n{TAGS}"
    )


TIKTOK_TAGS = "#pixelart #arcade #minigames #retrogaming #indiegame #gaming #fyp"


def tiktok_caption_for(name, episode):
    """TikTok: kurz, Link im Text ist dort nicht klickbar -> Kurzlink zum Abtippen."""
    game = load(name)
    return (
        f"🎮 {game.NAME.title()} | Episode #{episode} – who wins? Comment 1, 2, 3 or 4 👇 "
        "1 LUMI 💗 2 NYX 💜 3 TAY 💙 4 REX ❤️\n"
        f"Play {game.NAME.title()} yourself – free online: tinyurl.com/Arcade-Rivals 🕹️\n"
        f"{TIKTOK_TAGS}"
    )


def render(name, out_mp4, episode=None):
    """Rendert das Reel (Sieger fair ausgelost) und gibt die Info aus make_reel zurueck."""
    for attempt in range(3):  # bei einem Fehler mit neuem Startwert erneut versuchen
        cmd = [sys.executable, os.path.join(HERE, "make_reel.py"), "--game", name, "--out", out_mp4,
               "--seed", str(random.SystemRandom().randrange(1, 10 ** 6))]
        if episode:
            cmd += ["--episode", str(episode)]
        try:
            subprocess.run(cmd, check=True)
            break
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise
            print("Rendern fehlgeschlagen, neuer Versuch mit anderem Startwert.")
    with open(os.path.splitext(out_mp4)[0] + ".json", encoding="utf-8") as fh:
        return json.load(fh)


class Telegram:
    def __init__(self, token, chat_id):
        self.token, self.chat_id, self.offset = token, str(chat_id).strip(), None

    def call(self, method, files=None, http_timeout=120, **params):
        for attempt in range(3):
            try:
                resp = requests.post(f"https://api.telegram.org/bot{self.token}/{method}", data=params,
                                     files=files, timeout=http_timeout)
                break
            except requests.exceptions.ConnectionError:
                if attempt == 2:
                    raise
                time.sleep(5 * (attempt + 1))
        data = resp.json()
        if not data.get("ok"):
            raise RuntimeError(f"Telegram {method} fehlgeschlagen: {data.get('description')}")
        return data["result"]

    def send_text(self, text):
        return self.call("sendMessage", chat_id=self.chat_id, text=text)

    def send_video(self, path, caption, token):
        kb = {"inline_keyboard": [[
            {"text": "✅ Posten", "callback_data": f"ok:{token}"},
            {"text": "🔄 Neue Runde", "callback_data": f"new:{token}"},
            {"text": "❌ Heute nicht", "callback_data": f"no:{token}"},
        ]]}
        with open(path, "rb") as fh:
            msg = self.call("sendVideo", files={"video": (os.path.basename(path), fh, "video/mp4")},
                            chat_id=self.chat_id, caption=caption[:1024], supports_streaming="true",
                            width="1080", height="1920", reply_markup=json.dumps(kb))
        return msg["message_id"]

    def send_photo(self, path, caption=""):
        try:
            with open(path, "rb") as fh:
                self.call("sendPhoto", files={"photo": (os.path.basename(path), fh, "image/jpeg")},
                          chat_id=self.chat_id, caption=caption[:1024])
        except Exception as e:  # Vorschau des Titelbilds ist nur Beiwerk
            print(f"Titelbild-Vorschau fehlgeschlagen: {e}")

    def set_status(self, message_id, caption):
        try:
            self.call("editMessageCaption", chat_id=self.chat_id, message_id=message_id,
                      caption=caption[:1024], reply_markup=json.dumps({"inline_keyboard": []}))
        except RuntimeError as exc:
            print(f"Status nicht gesetzt: {exc}")

    def skip_old_updates(self):
        upd = self.call("getUpdates", offset=-1, timeout=0)
        if upd:
            self.offset = upd[-1]["update_id"] + 1

    def wait(self, token, deadline):
        """'ok', 'new', 'no' oder None (Zeit abgelaufen)."""
        while True:
            remaining = (deadline - datetime.now(timezone.utc)).total_seconds()
            if remaining <= 0:
                return None
            params = {"timeout": int(min(POLL_TIMEOUT, max(1, remaining))),
                      "allowed_updates": json.dumps(["callback_query"])}
            if self.offset is not None:
                params["offset"] = self.offset
            try:
                updates = self.call("getUpdates", http_timeout=POLL_TIMEOUT + 15, **params)
            except (requests.RequestException, RuntimeError) as exc:
                print(f"getUpdates-Fehler, neuer Versuch: {exc}")
                time.sleep(10)
                continue
            for u in updates:
                self.offset = u["update_id"] + 1
                d = parse_callback(u, self.chat_id, token)
                if d:
                    try:
                        self.call("answerCallbackQuery", callback_query_id=u["callback_query"]["id"],
                                  text={"ok": "Wird gepostet ✅", "new": "Neue Runde wird gerendert 🔄",
                                        "no": "Heute kein Post ❌"}[d])
                    except RuntimeError:
                        pass
                    return d


def parse_callback(update, chat_id, token):
    cq = update.get("callback_query")
    if not cq:
        return None
    if str(cq.get("message", {}).get("chat", {}).get("id")) != str(chat_id):
        return None
    if str(cq.get("from", {}).get("id")) != str(chat_id):
        return None
    action, _, tok = (cq.get("data") or "").partition(":")
    return action if tok == token and action in ("ok", "new", "no") else None


def utc_deadline(hhmm, now=None):
    """Heutiger Zeitpunkt HH:MM (UTC)."""
    now = now or datetime.now(timezone.utc)
    h, m = map(int, hhmm.split(":"))
    return now.replace(hour=h, minute=m, second=0, microsecond=0)


def today_berlin():
    return datetime.now(BERLIN).strftime("%Y-%m-%d")


def queue_path():
    return os.path.join(OUT_DIR, "next_post.json")


def load_queue():
    if os.path.exists(queue_path()):
        with open(queue_path(), encoding="utf-8") as fh:
            return json.load(fh)
    return None


def save_queue(post):
    with open(queue_path(), "w", encoding="utf-8") as fh:
        json.dump(post, fh, ensure_ascii=False, indent=2)


def write_output(**values):
    path = os.environ.get("GITHUB_OUTPUT")
    lines = [f"{k}={v}" for k, v in values.items()]
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def preview_text(info, episode, deadline, attempt, post_time="18:22"):
    local = deadline.astimezone(BERLIN).strftime("%H:%M")
    rank = " > ".join(info["ranking"])
    return (f"🎮 ARCADE RIVALS · Episode #{episode}\n{info['title']} · Sieger: {info['winner']} "
            f"{EMOJI.get(info['winner'], '')}\nReihenfolge: {rank}\nLänge: {info['reel_s']} s"
            + (f" · Runde {attempt + 1}" if attempt else "")
            + f"\n\nPost um {post_time} Uhr. Ohne Antwort bis {local} Uhr gilt es als freigegeben.")


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--until", help="Freigabe-Frist HH:MM (UTC, heute)")
    g.add_argument("--wait-minutes", type=int, help="Minuten Bedenkzeit ab Versand")
    g.add_argument("--check-queue", action="store_true")
    g.add_argument("--mark-posted", action="store_true")
    g.add_argument("--notify", help="Nur diesen Text per Telegram schicken")
    ap.add_argument("--game", help="Spiel erzwingen (sonst Spiel des Tages)")
    ap.add_argument("--post-time", default="18:22", help="nur fuer den Telegram-Text")
    ap.add_argument("--dry-run", action="store_true", help="nichts in die Warteschlange legen")
    args = ap.parse_args()

    bot, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    tg = Telegram(bot, chat) if bot and chat else None
    if args.notify:
        if tg:
            tg.send_text(args.notify)
        return
    if args.check_queue:
        q = load_queue()
        today = bool(q and q.get("date") == today_berlin())
        write_output(queued="true" if today and q.get("status") == "queued" else "false",
                     posted_today="true" if today and q.get("status") == "posted" else "false")
        return
    if args.mark_posted:
        q = load_queue()
        log = load_log()
        log.append({k: q[k] for k in ("episode", "date", "game", "winner", "ranking", "seed", "file")})
        with open(LOG_PATH, "w", encoding="utf-8") as fh:
            json.dump(log, fh, ensure_ascii=False, indent=2)
        q["status"] = "posted"
        save_queue(q)
        return

    name = args.game or game_of_day()
    episode = len(load_log()) + 1
    os.makedirs(OUT_DIR, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")
    if tg:
        tg.skip_old_updates()

    chosen = None
    for attempt in range(MAX_REROLLS + 1):
        fname = f"reel_{stamp}_{name}_{attempt}.mp4"
        path = os.path.join(OUT_DIR, fname)
        info = render(name, path, episode)
        if not tg:
            chosen = (fname, info)
            break
        deadline = (utc_deadline(args.until) if args.until
                    else datetime.now(timezone.utc) + timedelta(minutes=args.wait_minutes))
        token = secrets.token_hex(4)
        text = preview_text(info, episode, deadline, attempt, args.post_time)
        if info.get("cover"):
            tg.send_photo(os.path.join(OUT_DIR, info["cover"]), "🖼 Titelbild")
        msg_id = tg.send_video(path, text, token)
        decision = tg.wait(token, deadline)
        base = text.split("\n\n")[0]
        if decision == "new" and attempt < MAX_REROLLS:
            tg.set_status(msg_id, base + "\n\n🔄 Verworfen, neue Runde kommt …")
            continue
        if decision == "no":
            tg.set_status(msg_id, base + "\n\n❌ Heute kein Post.")
            write_output(queued="false")
            return
        status = {"ok": "✅ Freigegeben", "new": "✅ Letzte Runde erreicht, diese wird gepostet",
                  None: "⏰ Keine Antwort, gilt als freigegeben"}[decision]
        tg.set_status(msg_id, f"{base}\n\n{status} (Post um {args.post_time} Uhr).")
        chosen = (fname, info)
        break

    fname, info = chosen
    if args.dry_run:
        write_output(queued="false", file=fname)
        return
    from story import make_story
    story = fname.replace("reel_", "story_", 1)
    make_story(os.path.join(OUT_DIR, fname), os.path.join(OUT_DIR, story))
    with open(os.path.join(OUT_DIR, "next_story.json"), "w", encoding="utf-8") as fh:
        json.dump({"type": "story", "file": story, "branch": MEDIA_BRANCH}, fh, indent=2)
    save_queue({"type": "reel", "file": fname, "branch": MEDIA_BRANCH, "thumb_offset": THUMB_MS,
                "cover": info.get("cover"),
                "caption": caption_for(name, episode), "tiktok_caption": tiktok_caption_for(name, episode),
                "status": "queued", "date": today_berlin(),
                "episode": episode, "game": name, "winner": info["winner"], "ranking": info["ranking"],
                "seed": info["seed"], "story": story})
    write_output(queued="true", file=fname, story=story, cover=info.get("cover", ""))


if __name__ == "__main__":
    main()
