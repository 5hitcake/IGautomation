// Telegram-Webhook fuer den Selfie-Bot (personalisierte Fadenbilder).
// Nimmt Fotos NUR aus dem eigenen Chat (TELEGRAM_CHAT_ID) an und startet selfie_art.yml.
// Die Bildunterschrift waehlt die Platte: "kreis" / "quadrat" und "weiss" / "natur".
// Secrets: SELFIE_TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, GH_DISPATCH_TOKEN
// Weitergeleitete Bestellungen (Bildunterschrift mit "Bestellung #CODE" und "📧 E-Mail"): Die
// Kundendaten gehen NUR verschluesselt an GitHub (Workflow-Eingaben sind dort fuer alle sichtbar);
// der Workflow entschluesselt sie und schickt das Ergebnis per E-Mail (scripts/selfie_mail.py).
//
// Automatik mit Ko-fi (optional, braucht KV-Binding ORDERS und Secret KOFI_TOKEN):
//   /order speichert die Bestellung 7 Tage (Foto-ID, Optionen, Kundendaten);
//   /kofi bekommt von Ko-fi jede Zahlung (Webhook), sucht die Bestellnummer in der Nachricht
//   (sonst die E-Mail-Adresse) und startet das Fadenbild sofort. Unklare Faelle -> Telegram-Hinweis,
//   dann wie bisher von Hand weiterleiten.
// Telegram schickt bei jedem Aufruf den Header X-Telegram-Bot-Api-Secret-Token mit; der Wert
// wird aus dem Bot-Token abgeleitet (siehe webhookSecret) und beim setWebhook mitgegeben.

export const WORKFLOW = "selfie_art.yml";
const HELP =
  "📸 Schick mir ein Foto (am besten als Datei für volle Qualität).\n" +
  "Bildunterschrift wählt die Platte: kreis | quadrat und weiss | natur\n" +
  "Beispiel: „quadrat natur“. Ohne Angabe: Kreis, weiß.\n" +
  "Nach ~6 Minuten kommen Reel, Bild mit Tisch und Bild nur mit Platte zurück.\n" +
  "„anleitung“ schickt die Foto-Anleitung für Kunden (Deutsch + Englisch) zum Weiterleiten.";

export const GUIDE =
  "📸 So wird dein Fadenbild am schönsten:\n" +
  "1. Frontal – gerade in die Kamera schauen\n" +
  "2. Kamera auf Augenhöhe, nicht von unten\n" +
  "3. Licht von vorn oder seitlich (z. B. vor einem Fenster) – kein Gegenlicht, keine Nachtaufnahme\n" +
  "4. Gesicht füllt das Bild – Kopf und Schultern reichen\n" +
  "5. Augen offen, keine Sonnenbrille\n" +
  "6. Scharfes Originalfoto, kein Screenshot\n\n" +
  "📸 How to get the best string art portrait:\n" +
  "1. Face the camera – look straight into the lens\n" +
  "2. Camera at eye level, not from below\n" +
  "3. Light from the front or side (e.g. facing a window) – no backlight, no night shots\n" +
  "4. Fill the frame – head and shoulders are enough\n" +
  "5. Eyes open, no sunglasses\n" +
  "6. Sharp original photo, not a screenshot";

export function isGuideRequest(text) {
  return /^\/?(anleitung|guide|tipps?)\b/i.test((text || "").trim());
}

export async function webhookSecret(token) {
  const data = new TextEncoder().encode(`selfie-bot:${token}`);
  const hash = await crypto.subtle.digest("SHA-256", data);
  return [...new Uint8Array(hash)].map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 48);
}

const OPTION_WORDS = /^(kreis|rund|circle|quadrat|eckig|viereck|square|weiss|white|natur|natural)$/;  // wie selfie_art.py

// Nur die Platten-Woerter aus der Bildunterschrift (nie E-Mail oder andere Kundendaten)
export function captionOptions(caption) {
  return (caption || "").toLowerCase().replace(/,/g, " ").split(/\s+/)
    .filter((w) => OPTION_WORDS.test(w)).slice(0, 4).join(" ");
}

// Bestelldaten aus der vom Worker erzeugten Bildunterschrift, sonst null
export function parseOrder(caption) {
  const c = caption || "";
  const code = c.match(/Bestellung #([A-Z0-9]{6})/), email = c.match(/📧 (\S+@\S+)/);
  if (!code || !email) return null;
  const lang = (c.match(/🌐 (en|de|es|fr)\b/) || [, "en"])[1];
  return { c: code[1], e: email[1], l: lang, p: /Veröffentlichung ERLAUBT/.test(c) ? 1 : 0 };
}

async function mailKey(token) {
  const raw = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`selfie-mail:${token}`));
  return crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["encrypt"]);
}

// AES-GCM, Schluessel aus dem Bot-Token abgeleitet; Ergebnis base64url(iv + Geheimtext)
export async function sealOrder(order, token) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await mailKey(token),
    new TextEncoder().encode(JSON.stringify(order))));
  const all = new Uint8Array(12 + ct.length); all.set(iv); all.set(ct, 12);
  return btoa(String.fromCharCode(...all)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function pickImage(msg) {
  if (msg.document && /^image\//.test(msg.document.mime_type || "")) {
    return { file_id: msg.document.file_id, kind: "document" };
  }
  if (Array.isArray(msg.photo) && msg.photo.length) {
    const best = msg.photo.reduce((a, b) => ((a.file_size || 0) >= (b.file_size || 0) ? a : b));
    return { file_id: best.file_id, kind: "photo" };
  }
  return null;
}

async function tg(env, method, body) {
  return fetch(`https://api.telegram.org/bot${env.SELFIE_TELEGRAM_BOT_TOKEN}/${method}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

async function dispatch(env, inputs) {
  return fetch(`https://api.github.com/repos/${env.GH_REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GH_DISPATCH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "selfie-bot",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ ref: env.GH_REF || "main", inputs }),
  });
}

// ---------------------------------------------------------------- Bestellungen von der Studio-Seite
export const ORDER_ORIGIN = "https://5hitcake.github.io";
const CORS = {
  "Access-Control-Allow-Origin": ORDER_ORIGIN,
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
  "Access-Control-Max-Age": "86400",
};
const MAX_PHOTO = 6 * 1024 * 1024;
const SHAPES = ["circle", "square"];
const PANELS = ["white", "natural"];
const LANGS = ["en", "de", "es", "fr"];

export function orderCode() {
  const abc = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  const bytes = crypto.getRandomValues(new Uint8Array(6));
  return [...bytes].map((b) => abc[b % abc.length]).join("");
}

export function validateOrder(f) {
  const email = String(f.get("email") || "").trim();
  if (String(f.get("website") || "")) return "spam";          // Honigtopf-Feld ist fuer Menschen unsichtbar
  if (!/^[^\s@]{1,64}@[^\s@]{1,190}\.[^\s@]{2,}$/.test(email)) return "email";
  const photo = f.get("photo");
  if (!photo || typeof photo === "string" || !/^image\//.test(photo.type) || photo.size > MAX_PHOTO) return "photo";
  if (!SHAPES.includes(f.get("shape")) || !PANELS.includes(f.get("panel"))) return "options";
  if (!LANGS.includes(f.get("lang"))) return "lang";
  if (f.get("adult") !== "yes" || f.get("waiver") !== "yes") return "consent";  // 18+ und Widerrufs-Verzicht
  return null;
}

const json = (data, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json", ...CORS } });

async function handleOrder(request, env) {
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
  if (request.method !== "POST") return json({ error: "method" }, 405);
  const form = await request.formData().catch(() => null);
  if (!form) return json({ error: "form" }, 400);
  const problem = validateOrder(form);
  if (problem === "spam") return json({ code: orderCode() });   // Bots nichts verraten
  if (problem) return json({ error: problem }, 400);
  const code = orderCode();
  const shape = form.get("shape"), panel = form.get("panel");
  // Optionen zuerst: Foto einfach an den Bot weiterleiten -> er liest "circle white" usw.
  const caption =
    `${shape} ${panel}\n🛒 Bestellung #${code}\n📧 ${form.get("email").trim()}\n` +
    `🌐 ${form.get("lang")} · Foto-Check: ${form.get("check") || "ok"}\n` +
    `✅ 18+ bestätigt · Widerrufs-Verzicht bestätigt\n` +
    (form.get("publish") === "yes" ? "📣 Veröffentlichung ERLAUBT\n\n" : "🔒 Veröffentlichung NICHT erlaubt\n\n") +
    "➡️ Foto an den Bot weiterleiten, um das Fadenbild zu erstellen.";
  const auto = Boolean(env.ORDERS && env.KOFI_TOKEN);
  const tgForm = new FormData();
  tgForm.append("chat_id", env.TELEGRAM_CHAT_ID);
  tgForm.append("caption", auto ? caption.replace("➡️ Foto an den Bot weiterleiten, um das Fadenbild zu erstellen.",
    "💳 Startet automatisch, sobald die Ko-fi-Zahlung eingeht (sonst Foto an den Bot weiterleiten).") : caption);
  tgForm.append("document", form.get("photo"), `bestellung_${code}.jpg`);
  const res = await fetch(`https://api.telegram.org/bot${env.SELFIE_TELEGRAM_BOT_TOKEN}/sendDocument`, {
    method: "POST", body: tgForm,
  });
  if (!res.ok) return json({ error: "deliver" }, 502);
  if (auto) {
    const sent = (await res.json().catch(() => ({}))).result || {};
    if (sent.document?.file_id) {
      const email = form.get("email").trim();
      const rec = { f: sent.document.file_id, m: sent.message_id, s: `${shape} ${panel}`,
                    o: { c: code, e: email, l: form.get("lang"), p: form.get("publish") === "yes" ? 1 : 0 } };
      await env.ORDERS.put(`o:${code}`, JSON.stringify(rec), { expirationTtl: ORDER_TTL });
      await env.ORDERS.put(`e:${await emailKey(email)}`, code, { expirationTtl: ORDER_TTL });
    }
  }
  return json({ code });
}

const ORDER_TTL = 7 * 24 * 3600;
const CODE_RE = /[A-HJ-NP-Z2-9]{6}/g;   // Alphabet von orderCode()

async function emailKey(email) {
  const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(email.trim().toLowerCase()));
  return [...new Uint8Array(h)].slice(0, 16).map((b) => b.toString(16).padStart(2, "0")).join("");
}

// Ko-fi-Webhook: application/x-www-form-urlencoded mit Feld "data" (JSON)
async function handleKofi(request, env) {
  if (request.method !== "POST") return new Response("ok");
  const form = await request.formData().catch(() => null);
  let data = null;
  try { data = JSON.parse(form?.get("data") || ""); } catch { data = null; }
  if (!data || !env.KOFI_TOKEN || data.verification_token !== env.KOFI_TOKEN) {
    return new Response("forbidden", { status: 403 });
  }
  const say = (text, reply) => tg(env, "sendMessage", { chat_id: env.TELEGRAM_CHAT_ID, text,
    ...(reply ? { reply_to_message_id: reply, allow_sending_without_reply: true } : {}) });
  if (!env.ORDERS) return new Response("ok");
  const txId = String(data.kofi_transaction_id || data.message_id || "");
  if (txId && await env.ORDERS.get(`k:${txId}`)) return new Response("ok");   // Ko-fi wiederholt Aufrufe
  if (txId) await env.ORDERS.put(`k:${txId}`, "1", { expirationTtl: 30 * 24 * 3600 });

  const amount = Number.parseFloat(data.amount || "0");
  const who = `${data.amount || "?"} ${data.currency || ""} von ${data.from_name || "?"}`.trim();
  // Bestellnummer in der Nachricht, sonst ueber die E-Mail-Adresse
  let code = null;
  for (const c of String(data.message || "").toUpperCase().match(CODE_RE) || []) {
    if (await env.ORDERS.get(`o:${c}`)) { code = c; break; }
  }
  if (!code && data.email) code = await env.ORDERS.get(`e:${await emailKey(String(data.email))}`);
  if (!code) {
    if (data.type === "Shop Order" || /[A-HJ-NP-Z2-9]{6}/.test(String(data.message || "").toUpperCase())) {
      await say(`💶 Ko-fi-Zahlung (${who}), aber keine passende Bestellung gefunden.\n` +
        `Nachricht: „${String(data.message || "–").slice(0, 200)}“\nBitte die Bestellung von Hand an den Bot weiterleiten.`);
    }
    return new Response("ok");
  }
  const rec = JSON.parse(await env.ORDERS.get(`o:${code}`) || "null");
  if (!rec) return new Response("ok");
  if (!(amount >= Number(env.MIN_PRICE || 5))) {
    await say(`💶 Zahlung für #${code} (${who}) liegt unter dem Preis – nicht automatisch gestartet.`, rec.m);
    return new Response("ok");
  }
  await env.ORDERS.delete(`o:${code}`);                     // nie doppelt erstellen
  const res = await dispatch(env, { file_id: rec.f, options: rec.s, message_id: String(rec.m || ""),
                                    order: await sealOrder(rec.o, env.SELFIE_TELEGRAM_BOT_TOKEN) });
  await say(res.ok
    ? `💶 Zahlung für #${code} eingegangen (${who}).\n⏳ Fadenbild wird erstellt und automatisch per E-Mail geschickt.`
    : `⚠️ Zahlung für #${code} eingegangen (${who}), aber der Auftrag startete nicht (GitHub ${res.status}). ` +
      "Bitte die Bestellung von Hand an den Bot weiterleiten.", rec.m);
  return new Response("ok");
}

export default {
  async fetch(request, env) {
    const path = new URL(request.url).pathname;
    if (path === "/order") return handleOrder(request, env);
    if (path === "/kofi") return handleKofi(request, env);
    if (request.method !== "POST") return new Response("ok");
    const secret = await webhookSecret(env.SELFIE_TELEGRAM_BOT_TOKEN || "");
    if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== secret) {
      return new Response("forbidden", { status: 403 });
    }
    const update = await request.json().catch(() => ({}));
    const msg = update.message;
    if (!msg || String(msg.chat?.id) !== String(env.TELEGRAM_CHAT_ID)) return new Response("ok");

    const image = pickImage(msg);
    if (!image) {
      const text = isGuideRequest(msg.text) ? GUIDE : HELP;
      await tg(env, "sendMessage", { chat_id: msg.chat.id, text });
      return new Response("ok");
    }
    const options = captionOptions(msg.caption);
    const order = parseOrder(msg.caption);
    if (order && env.ORDERS) await env.ORDERS.delete(`o:${order.c}`);   // von Hand gestartet: Ko-fi startet nicht nochmal
    const sealed = order ? await sealOrder(order, env.SELFIE_TELEGRAM_BOT_TOKEN) : "";
    const res = await dispatch(env, { file_id: image.file_id, options, message_id: String(msg.message_id),
                                      order: sealed });
    const mail = order ? `\n📧 Danach automatisch per E-Mail an ${order.e} (Bestellung #${order.c}).` : "";
    const text = res.ok
      ? `⏳ Fadenbild wird erstellt (${options || "kreis weiss"}) – ca. 6 Minuten.${mail}`
      : `⚠️ Konnte den Auftrag nicht starten (GitHub ${res.status}).`;
    await tg(env, "sendMessage", { chat_id: msg.chat.id, text, reply_to_message_id: msg.message_id });
    return new Response("ok");
  },
};
