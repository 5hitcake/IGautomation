"""Freigabe von Caption + Hashtags per Telegram, bevor @grillbibel postet.

Schickt das erste Vorschaubild (Karussell-Titelslide bzw. erstes Reel-Frame)
zusammen mit Text + Hashtags an den eigenen Telegram-Chat:
  ✅ Posten    -> wird veroeffentlicht
  ❌ Verwerfen -> dieser Post faellt heute aus
  keine Reaktion bis zur Deadline -> wird automatisch gepostet (wie bei den
  anderen Accounts in diesem Repo)

Nutzt denselben Telegram-Mechanismus wie people_review.py, aber mit eigenem
Bot-Token (GRILLBIBEL_TELEGRAM_BOT_TOKEN) und ohne Reroll - das Bild steht
schon fest, nur Text/Hashtags werden geprueft.

Nutzung:
  python grillbibel_review.py --image assets/grillbibel_generated/pulledpork/slide_1.jpg \
      --caption-file /tmp/caption.txt --wait-minutes 120 --label "Karussell: Pulled Pork"
"""
import argparse
import os
import time
from datetime import datetime, timedelta, timezone

from people_review import Telegram  # gleiches scripts/-Verzeichnis, gleicher Callback-Mechanismus

APPROVE, REJECT = "approve", "reject"


def send_for_review(tg, image_path, caption, label, deadline, now=None):
    now = now or (lambda: datetime.now(timezone.utc))
    tg.skip_old_updates()
    token = f"gb-{int(time.time())}"
    keyboard = {"inline_keyboard": [[
        {"text": "✅ Posten", "callback_data": f"{APPROVE}:{token}"},
        {"text": "❌ Verwerfen", "callback_data": f"{REJECT}:{token}"},
    ]]}
    header = f"🔥 {label}\nOhne Antwort wird automatisch gepostet.\n\n"
    full_caption = (header + caption)[:1024]
    with open(image_path, "rb") as f:
        msg = tg.call("sendPhoto", files={"photo": (os.path.basename(image_path), f.read(), "image/jpeg")},
                      chat_id=tg.chat_id, caption=full_caption, reply_markup=__import__("json").dumps(keyboard))
    msg_id = msg["message_id"]

    while True:
        remaining = (deadline - now()).total_seconds()
        if remaining <= 0:
            tg.set_status(msg_id, f"⏰ Keine Antwort - wird jetzt gepostet.\n\n{caption[:900]}")
            return True
        hit = tg.wait_for_any([token], deadline, now=now)
        if hit is None:
            tg.set_status(msg_id, f"⏰ Keine Antwort - wird jetzt gepostet.\n\n{caption[:900]}")
            return True
        _, decision = hit
        if decision == APPROVE:
            tg.set_status(msg_id, f"✅ Freigegeben.\n\n{caption[:900]}")
            return True
        if decision == REJECT:
            tg.set_status(msg_id, "❌ Verworfen - heute kein Post.")
            return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    parser.add_argument("--caption-file", required=True)
    parser.add_argument("--label", default="Grillbibel-Post")
    parser.add_argument("--wait-minutes", type=int, default=120)
    args = parser.parse_args()

    token = os.environ.get("GRILLBIBEL_TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    with open(args.caption_file, encoding="utf-8") as f:
        caption = f.read()

    if not token or not chat_id:
        print("Kein Grillbibel-Telegram-Bot konfiguriert - ohne Rueckfrage freigegeben.")
        print("publish=true")
        return

    tg = Telegram(token, chat_id)
    deadline = datetime.now(timezone.utc) + timedelta(minutes=args.wait_minutes)
    approved = send_for_review(tg, args.image, caption, args.label, deadline)

    path = os.environ.get("GITHUB_OUTPUT")
    line = f"publish={'true' if approved else 'false'}\n"
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
    print(line.strip())


if __name__ == "__main__":
    main()
