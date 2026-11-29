# ruff: noqa: E501  (eingebettetes JavaScript)
"""Ko-fi-Automatik im Selfie-Bot: Bestellung merken -> Zahlung per Webhook -> Fadenbild starten."""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")

SCRIPT = r"""
import * as m from "./cloudflare/selfie_bot/src/index.js";
const kv = new Map();
const ORDERS = { get: async (k) => kv.get(k) ?? null, put: async (k, v) => { kv.set(k, v); },
                 delete: async (k) => { kv.delete(k); } };
const calls = [];
globalThis.fetch = async (url, opt) => {
  const body = opt.body instanceof FormData ? Object.fromEntries(opt.body) : JSON.parse(opt.body);
  calls.push({ url: String(url), body });
  if (String(url).endsWith("/sendDocument"))
    return new Response(JSON.stringify({ ok: true, result: { message_id: 77, document: { file_id: "FILE1" } } }));
  return String(url).includes("api.github.com") ? new Response(null, { status: 204 }) : new Response("{}");
};
const env = { SELFIE_TELEGRAM_BOT_TOKEN: "x", TELEGRAM_CHAT_ID: "42", GH_REPO: "a/b", ORDERS, KOFI_TOKEN: "KT" };
async function order(email) {
  const f = new FormData();
  const base = { photo: new File([new Uint8Array(10)], "p.jpg", { type: "image/jpeg" }), email,
                 shape: "square", panel: "natural", lang: "fr", adult: "yes", waiver: "yes", publish: "yes" };
  for (const [k, v] of Object.entries(base)) f.append(k, v);
  const r = await m.default.fetch(new Request("https://w.dev/order", { method: "POST", body: f }), env);
  return (await r.json()).code;
}
async function kofi(data) {
  const f = new FormData(); f.append("data", JSON.stringify(data));
  return (await m.default.fetch(new Request("https://w.dev/kofi", { method: "POST", body: f }), env)).status;
}
const gh = () => calls.filter((c) => c.url.includes("api.github.com"));
const tgText = () => calls.filter((c) => c.url.endsWith("/sendMessage")).map((c) => c.body.text);
const out = {};
const code = await order("Kunde@Example.org");
out.caption = calls[0].body.caption;
out.stored = kv.has(`o:${code}`);
out.wrong_token = await kofi({ verification_token: "nope", message: code, amount: "5.00" });
out.after_wrong = gh().length;
out.ok = await kofi({ verification_token: "KT", kofi_transaction_id: "T1", type: "Shop Order",
                      message: `order #${code.toLowerCase()} thanks`, amount: "5.00", currency: "EUR", from_name: "Anna" });
out.dispatch = gh()[0]?.body.inputs;
out.retry = await kofi({ verification_token: "KT", kofi_transaction_id: "T1", message: code, amount: "5.00" });
out.second = await kofi({ verification_token: "KT", kofi_transaction_id: "T2", message: code, amount: "5.00" });
out.gh_count = gh().length;
// ohne Nummer, aber gleiche E-Mail
const code2 = await order("b@example.org");
await kofi({ verification_token: "KT", kofi_transaction_id: "T3", type: "Shop Order", message: "",
             email: "B@example.org", amount: "6", currency: "EUR" });
out.by_email = gh().length;
// zu wenig bezahlt
const code3 = await order("c@example.org");
await kofi({ verification_token: "KT", kofi_transaction_id: "T4", message: code3, amount: "1.00" });
out.low = gh().length; out.low_kept = kv.has(`o:${code3}`);
// unbekannt
await kofi({ verification_token: "KT", kofi_transaction_id: "T5", type: "Shop Order", message: "hi", amount: "5" });
out.texts = tgText();
console.log(JSON.stringify(out));
"""


def test_kofi_flow():
    res = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT,
                         capture_output=True, text=True, check=True)
    out = json.loads(res.stdout)
    assert "Startet automatisch" in out["caption"] and out["stored"]
    assert out["wrong_token"] == 403 and out["after_wrong"] == 0
    assert out["ok"] == 200
    inp = out["dispatch"]
    assert inp["file_id"] == "FILE1" and inp["options"] == "square natural" and inp["message_id"] == "77"
    assert inp["order"] and "example.org" not in json.dumps(inp)  # Kundendaten nur verschluesselt
    assert out["retry"] == 200 and out["second"] == 200 and out["gh_count"] == 1  # nie doppelt
    assert out["by_email"] == 2  # Zuordnung ueber die E-Mail-Adresse
    assert out["low"] == 2 and out["low_kept"]  # zu wenig bezahlt: nicht gestartet, Bestellung bleibt
    texts = "\n".join(out["texts"])
    assert "eingegangen" in texts and "unter dem Preis" in texts and "keine passende Bestellung" in texts
