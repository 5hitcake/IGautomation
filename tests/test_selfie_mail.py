"""E-Mail-Lieferung: Bot verschluesselt Bestelldaten, Workflow entschluesselt und baut die Mail."""
import json
import os
import shutil
import subprocess

import pytest
import selfie_mail as sm

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
node = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
CAPTION = ("circle natural\n🛒 Bestellung #TVS54H\n📧 kunde@example.org\n🌐 de · Foto-Check: ok\n"
           "✅ 18+ bestätigt · Widerrufs-Verzicht bestätigt\n📣 Veröffentlichung ERLAUBT\n\n➡️ weiterleiten")


@node
def test_worker_seals_order_and_never_passes_email_in_options():
    script = f"""
import * as m from "./cloudflare/selfie_bot/src/index.js";
const cap = {json.dumps(CAPTION)};
const order = m.parseOrder(cap);
console.log(JSON.stringify({{ options: m.captionOptions(cap), order,
  sealed: await m.sealOrder(order, "TOKEN123"), none: m.parseOrder("quadrat natur") }}));
"""
    out = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                                    capture_output=True, text=True, check=True).stdout)
    assert out["options"] == "circle natural"
    assert out["none"] is None
    assert out["order"] == {"c": "TVS54H", "e": "kunde@example.org", "l": "de", "p": 1}
    assert "kunde" not in out["sealed"] and "TVS54H" not in out["sealed"]
    assert sm.unseal(out["sealed"], "TOKEN123") == out["order"]
    with pytest.raises(Exception):
        sm.unseal(out["sealed"], "falscher-token")


def _result(tmp_path, video_bytes=1000):
    paths = {}
    for key, name, size in (("video", "fadenbild.mp4", video_bytes),
                            ("tisch", "fadenbild_tisch.jpg", 500), ("platte", "fadenbild_platte.png", 500)):
        p = tmp_path / name
        p.write_bytes(b"x" * size)
        paths[key] = str(p)
    return paths


@pytest.mark.parametrize("lang,word", [("de", "Widerrufsrecht"), ("en", "withdrawal"),
                                       ("es", "desistimiento"), ("fr", "rétractation"), ("xx", "withdrawal")])
def test_mail_language_attachments_and_waiver_confirmation(tmp_path, lang, word):
    order = {"c": "ABC123", "e": "kunde@example.org", "l": lang, "p": 0}
    msg, video_ok = sm.build(order, _result(tmp_path), "shop@example.com")
    body = msg.get_body(("plain",)).get_content()
    assert video_ok and msg["To"] == "kunde@example.org" and msg["Bcc"] == "shop@example.com"
    assert "ABC123" in msg["Subject"] and word in body and "19 UStG" in body
    names = [a.get_filename() for a in msg.iter_attachments()]
    assert names == ["stringart_ABC123_reel.mp4", "stringart_ABC123_table.jpg", "stringart_ABC123_board.png"]


def test_too_large_video_is_left_out(tmp_path):
    order = {"c": "ABC123", "e": "k@example.org", "l": "de", "p": 1}
    msg, video_ok = sm.build(order, _result(tmp_path, sm.MAX_BYTES + 1), "shop@example.com")
    assert not video_ok and len(list(msg.iter_attachments())) == 2
    assert "zu groß" in msg.get_body(("plain",)).get_content()


def test_mask_hides_address():
    assert sm.mask("kunde@example.org") == "k***@example.org"


def test_workflow_passes_order_only_via_env():
    wf = open(os.path.join(ROOT, ".github", "workflows", "selfie_art.yml"), encoding="utf-8").read()
    assert "ORDER: ${{ github.event.inputs.order }}" in wf
    assert '--order "$ORDER"' in wf and "secrets.MAIL_APP_PASSWORD" in wf
