"""Studio-Webseite (docs/studio) und Bestell-Annahme im Selfie-Bot-Worker."""
import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
STUDIO = os.path.join(ROOT, "docs", "studio")
node = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


def _read(name):
    with open(os.path.join(STUDIO, name), encoding="utf-8") as f:
        return f.read()


@node
def test_all_languages_have_all_texts():
    js = "globalThis.window={};" + _read("i18n.js") + ";console.log(JSON.stringify(window.I18N))"
    data = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert set(data) == {"en", "de", "es", "fr"}
    for lang, texts in data.items():
        assert set(texts) == set(data["en"]), f"{lang}: fehlende/zusaetzliche Texte"


def test_every_i18n_key_used_in_html_exists():
    keys = set(re.findall(r'data-i18n="([a-z0-9_]+)"', _read("index.html")))
    en = _read("i18n.js").split("de: {", 1)[0]
    missing = [k for k in keys if not re.search(rf"\b{k}:", en)]
    assert not missing, missing


def test_orders_stay_closed_until_legal_pages_are_complete():
    cfg = _read("config.js")
    open_ = re.search(r"ordersOpen:\s*(true|false)", cfg).group(1) == "true"
    legal = re.sub(r"<!--.*?-->", "", _read("privacy.html") + _read("imprint.html") + _read("terms.html"),
                   flags=re.S)
    placeholders = re.findall(r"\[[^\]<]{3,}\]", legal)
    if open_:
        assert not placeholders, f"Impressum/Datenschutz noch unvollstaendig: {placeholders[:3]}"


@node
def test_worker_order_endpoint():
    script = r"""
import * as m from "./cloudflare/selfie_bot/src/index.js";
const sent = [];
globalThis.fetch = async (url, opt) => { sent.push(opt.body.get("caption")); return new Response("{}"); };
const env = { SELFIE_TELEGRAM_BOT_TOKEN: "x", TELEGRAM_CHAT_ID: "42" };
const photo = new File([new Uint8Array(10)], "p.jpg", { type: "image/jpeg" });
async function post(extra) {
  const f = new FormData();
  const base = { photo, email: "a@b.de", shape: "circle", panel: "white", lang: "de",
                 adult: "yes", waiver: "yes", publish: "no", ...extra };
  for (const [k, v] of Object.entries(base)) f.append(k, v);
  const r = await m.default.fetch(new Request("https://w.dev/order", { method: "POST", body: f }), env);
  return r.status;
}
const out = {
  ok: await post({}), bad_mail: await post({ email: "x" }), bad_shape: await post({ shape: "star" }),
  no_adult: await post({ adult: "no" }), no_waiver: await post({ waiver: "" }),
  publish_ok: await post({ publish: "yes" }),
  spam: await post({ website: "x" }), sent: sent.length, caption: sent[0], caption2: sent[1],
};
console.log(JSON.stringify(out));
"""
    res = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True, check=True)
    out = json.loads(res.stdout)
    assert out["ok"] == 200 and out["bad_mail"] == 400 and out["bad_shape"] == 400
    assert out["no_adult"] == 400 and out["no_waiver"] == 400  # 18+ und Widerrufs-Verzicht Pflicht
    assert out["spam"] == 200 and out["sent"] == 2  # Spam wird still verworfen
    assert "NICHT erlaubt" in out["caption"] and "ERLAUBT" in out["caption2"]
    assert out["caption"].startswith("circle white")  # Weiterleiten an den Bot -> Optionen erkannt


def test_publication_flag_reaches_telegram():
    js = open(os.path.join(ROOT, "cloudflare", "selfie_bot", "src", "index.js"), encoding="utf-8").read()
    assert "Veröffentlichung ERLAUBT" in js and "Veröffentlichung NICHT erlaubt" in js


def test_order_form_has_required_and_optional_boxes():
    html = _read("index.html")
    for box in ("adult", "consent", "waiver"):
        assert re.search(rf'id="{box}" required', html), box
    assert 'id="publish">' in html  # freiwillig, nicht vorausgewaehlt


def test_share_preview_and_buttons():
    html = _read("index.html")
    for prop in ("og:title", "og:description", "og:image", "og:url"):
        assert f'property="{prop}"' in html, prop
    img = re.search(r'property="og:image" content="([^"]+)"', html).group(1)
    assert img.startswith("https://") and os.path.exists(os.path.join(STUDIO, "img", "share.jpg"))
    assert "wa.me" in _read("app.js") and "navigator.share" in _read("app.js")
    assert html.count("data-share") >= 2


def test_preview_has_watermark():
    assert 'class="wm"' in _read("index.html") and ".preview .wm" in _read("studio.css")
    assert "contextmenu" in _read("app.js")


def test_selfie_camera_button():
    html = _read("index.html")
    assert 'id="camera" accept="image/*" capture="user"' in html and 'data-i18n="s1_cam"' in html
    assert '$("camera")' in _read("app.js")


def test_assets_have_one_cache_version():
    """Neue Texte/Funktionen sofort sichtbar: alle lokalen CSS/JS mit derselben ?v=-Version laden
    (bei jeder Aenderung an css/js die Version in allen HTML-Dateien hochzaehlen)."""
    html = "".join(_read(f) for f in ("index.html", "privacy.html", "imprint.html", "terms.html"))
    refs = re.findall(r'(?:src|href)="((?:studio\.css|config\.js|i18n\.js|app\.js|effects\.js)[^"]*)"', html)
    assert refs and all("?v=" in r for r in refs), refs
    assert len({r.split("?v=")[1] for r in refs}) == 1


def test_whatsapp_support_button():
    html, app, cfg = _read("index.html"), _read("app.js"), _read("config.js")
    assert 'id="support"' in html and 'id="support-footer"' in html
    assert "supportWhatsApp" in cfg and "wa.me/${num}" in app and "support_msg_order" in app
