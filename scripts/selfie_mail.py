"""Fertiges Fadenbild per E-Mail an den Kunden schicken (Gmail per SMTP).

  python scripts/selfie_mail.py send --dir OUT --order SEALED [--reply-to MSG_ID]

SEALED kommt verschluesselt vom Selfie-Bot (cloudflare/selfie_bot, sealOrder): AES-GCM mit einem
aus SELFIE_TELEGRAM_BOT_TOKEN abgeleiteten Schluessel, damit E-Mail-Adressen nie im Klartext in den
(oeffentlich sichtbaren) Workflow-Eingaben stehen. Inhalt: {"c": Bestellnummer, "e": E-Mail,
"l": Sprache, "p": Veroeffentlichung erlaubt 0/1}.

Braucht MAIL_USER (Gmail-Adresse) und MAIL_APP_PASSWORD (Google-App-Passwort), zum Melden an
den Besitzer ausserdem SELFIE_TELEGRAM_BOT_TOKEN und TELEGRAM_CHAT_ID.
Die E-Mail-Adresse wird nie ins Log geschrieben.
"""

import argparse
import base64
import hashlib
import json
import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MAX_BYTES = 18 * 1024 * 1024  # Gmail: 25 MB inkl. Base64-Aufschlag (~33 %)
SITE = "https://5hitcake.github.io/IGautomation/studio/"

TEXT = {
    "en": {
        "subject": "Your string art portrait is ready 🧵 (order #{c})",
        "hello": "Hi,",
        "body": "thank you for your order! Your personal string art portrait is attached:",
        "files": ["🎬 the video reel with sound", "🖼️ the finished piece on the wooden table",
                  "🪵 the board alone as a transparent PNG"],
        "no_video": "The video was too large for e-mail – we will send it to you separately.",
        "waiver": "As requested, we started creating your digital content before the end of the withdrawal "
                  "period; you confirmed that your right of withdrawal expires with delivery.",
        "pub_yes": "You allowed us to show your string art on @stringart.daily. You can withdraw this "
                   "at any time by replying to this e-mail.",
        "pub_no": "We will not publish your portrait.",
        "price": "Order #{c} · €5.00 · No VAT charged (small business, § 19 UStG).",
        "bye": "Enjoy it – and feel free to tag @stringart.daily when you share it!",
    },
    "de": {
        "subject": "Dein Fadenbild ist fertig 🧵 (Bestellung #{c})",
        "hello": "Hallo,",
        "body": "danke für deine Bestellung! Im Anhang findest du dein persönliches Fadenbild:",
        "files": ["🎬 das Video-Reel mit Ton", "🖼️ das fertige Bild auf dem Holztisch",
                  "🪵 die Platte allein als transparentes PNG"],
        "no_video": "Das Video war zu groß für eine E-Mail – wir schicken es dir separat.",
        "waiver": "Wie von dir verlangt, haben wir vor Ablauf der Widerrufsfrist mit der Erstellung der "
                  "digitalen Inhalte begonnen; du hast bestätigt, dass dein Widerrufsrecht mit der "
                  "Lieferung erlischt.",
        "pub_yes": "Du hast erlaubt, dass wir dein Fadenbild auf @stringart.daily zeigen. Du kannst das "
                   "jederzeit widerrufen – antworte einfach auf diese E-Mail.",
        "pub_no": "Dein Porträt wird nicht veröffentlicht.",
        "price": "Bestellung #{c} · 5,00 € · Gemäß § 19 UStG wird keine Umsatzsteuer berechnet.",
        "bye": "Viel Freude damit – und markiere gern @stringart.daily, wenn du es teilst!",
    },
    "es": {
        "subject": "Tu retrato de hilo está listo 🧵 (pedido #{c})",
        "hello": "¡Hola!",
        "body": "Gracias por tu pedido. Adjuntamos tu retrato personal de hilo:",
        "files": ["🎬 el vídeo reel con sonido", "🖼️ la obra terminada sobre la mesa de madera",
                  "🪵 solo el tablero como PNG transparente"],
        "no_video": "El vídeo era demasiado grande para el e-mail; te lo enviaremos por separado.",
        "waiver": "Tal como solicitaste, empezamos a crear el contenido digital antes de que terminara el "
                  "plazo de desistimiento; confirmaste que tu derecho de desistimiento se extingue con "
                  "la entrega.",
        "pub_yes": "Nos permitiste mostrar tu obra en @stringart.daily. Puedes retirar este permiso en "
                   "cualquier momento respondiendo a este e-mail.",
        "pub_no": "No publicaremos tu retrato.",
        "price": "Pedido #{c} · 5,00 € · Sin IVA (pequeña empresa, § 19 UStG).",
        "bye": "¡Que lo disfrutes! Si lo compartes, etiqueta a @stringart.daily.",
    },
    "fr": {
        "subject": "Ton portrait en fils est prêt 🧵 (commande #{c})",
        "hello": "Bonjour,",
        "body": "merci pour ta commande ! Tu trouveras ton portrait personnel en fils en pièce jointe :",
        "files": ["🎬 la vidéo reel avec le son", "🖼️ l'œuvre terminée sur la table en bois",
                  "🪵 la planche seule en PNG transparent"],
        "no_video": "La vidéo était trop lourde pour un e-mail – nous te l'enverrons séparément.",
        "waiver": "Comme tu l'as demandé, nous avons commencé la création du contenu numérique avant la fin "
                  "du délai de rétractation ; tu as confirmé que ton droit de rétractation prend fin à "
                  "la livraison.",
        "pub_yes": "Tu nous as autorisés à montrer ton œuvre sur @stringart.daily. Tu peux retirer cette "
                   "autorisation à tout moment en répondant à cet e-mail.",
        "pub_no": "Nous ne publierons pas ton portrait.",
        "price": "Commande #{c} · 5,00 € · TVA non applicable (petite entreprise, § 19 UStG).",
        "bye": "Profite bien – et n'hésite pas à identifier @stringart.daily si tu le partages !",
    },
}


def unseal(sealed, token):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    raw = base64.urlsafe_b64decode(sealed + "=" * (-len(sealed) % 4))
    key = hashlib.sha256(f"selfie-mail:{token}".encode()).digest()
    return json.loads(AESGCM(key).decrypt(raw[:12], raw[12:], None))


def mask(email):
    name, _, domain = email.partition("@")
    return f"{name[:1]}***@{domain}"


def build(order, result, sender):
    t = TEXT.get(order.get("l"), TEXT["en"])
    files = [(result["video"], "video", "mp4", "reel.mp4"), (result["tisch"], "image", "jpeg", "table.jpg"),
             (result["platte"], "image", "png", "board.png")]
    total = sum(os.path.getsize(f[0]) for f in files)
    video_ok = total <= MAX_BYTES
    if not video_ok:
        files = files[1:]
    lines = [t["hello"], "", t["body"]] + [f"  {f}" for f in (t["files"] if video_ok else t["files"][1:])]
    if not video_ok:
        lines += ["", t["no_video"]]
    lines += ["", t["pub_yes"] if order.get("p") else t["pub_no"], "", t["waiver"], "", t["bye"], "",
              "String Art Studio · @stringart.daily", SITE, t["price"].format(c=order["c"])]
    msg = EmailMessage()
    msg["Subject"] = t["subject"].format(c=order["c"])
    msg["From"] = formataddr(("String Art Studio", sender))
    msg["To"] = order["e"]
    msg["Bcc"] = sender  # Kopie als Liefernachweis
    msg["Message-ID"] = make_msgid(domain=sender.split("@")[-1])
    msg.set_content("\n".join(lines))
    for path, maintype, subtype, name in files:
        with open(path, "rb") as f:
            msg.add_attachment(f.read(), maintype=maintype, subtype=subtype,
                               filename=f"stringart_{order['c']}_{name}")
    return msg, video_ok


def send(out, sealed, reply_to=""):
    import selfie_telegram as tg

    order = unseal(sealed, os.environ["SELFIE_TELEGRAM_BOT_TOKEN"])
    user, password = os.environ.get("MAIL_USER", ""), os.environ.get("MAIL_APP_PASSWORD", "")
    if not user or not password:
        tg.error(f"⚠️ E-Mail für Bestellung #{order['c']} nicht gesendet: MAIL_USER / MAIL_APP_PASSWORD "
                 "fehlen als GitHub-Secrets. Bitte die Dateien von Hand schicken.", reply_to)
        return 0  # schon gemeldet; kein zweiter Fehlerhinweis
    with open(os.path.join(out, "ergebnis.json")) as f:
        result = json.load(f)
    msg, video_ok = build(order, result, user)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=120) as s:
        s.login(user, password)
        s.send_message(msg)
    note = "" if video_ok else "\n⚠️ Video war zu groß und fehlt – bitte separat schicken."
    tg.error(f"📧 Bestellung #{order['c']} per E-Mail an {mask(order['e'])} geliefert.{note}", reply_to)
    print(f"E-Mail fuer Bestellung #{order['c']} gesendet.")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["send"])
    ap.add_argument("--dir", required=True)
    ap.add_argument("--order", required=True)
    ap.add_argument("--reply-to", default="")
    a = ap.parse_args()
    return send(a.dir, a.order, a.reply_to)


if __name__ == "__main__":
    sys.exit(main())
