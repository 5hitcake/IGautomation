// Namen: Pruefung der Spielernamen und zufaellige Bot-Namen.

export const NAME_RE = /^[A-Z0-9_-]{3,12}$/;

// Grobe Sperrliste (Teilwoerter, de/en). Bewusst kurz, wird bei Bedarf erweitert.
const BLOCKED = [
  "FICK", "FUCK", "SHIT", "SCHEISS", "HURE", "NAZI", "HITLER", "HEIL", "NIGG", "NEGER",
  "FOTZE", "SCHLAMPE", "BITCH", "WICHS", "PENIS", "VAGINA", "SEX", "PORN", "ARSCH",
  "SPAST", "KANAK", "SCHWUCHTEL", "FAGG", "CUNT", "DICK", "PUSSY", "SS88", "1488", "KKK",
  "ADMIN", "MODERATOR", "ARCADERIVAL",
];
const RESERVED = ["LUMI", "NYX", "TAY", "REX"];

export function normalizeName(raw) {
  return String(raw || "").trim().toUpperCase().replace(/\s+/g, "_");
}

export function checkName(raw) {
  const name = normalizeName(raw);
  if (!NAME_RE.test(name)) return { ok: false, name, reason: "3-12 characters: A-Z, 0-9, _ or -" };
  // Zahlen-Ersatz (L33T) fuer die Sperrliste zurueckdrehen
  const plain = name.replace(/[_-]/g, "").replace(/0/g, "O").replace(/1/g, "I").replace(/3/g, "E")
    .replace(/4/g, "A").replace(/5/g, "S").replace(/7/g, "T");
  if (BLOCKED.some((b) => plain.includes(b) || name.includes(b))) return { ok: false, name, reason: "This name is not allowed" };
  if (RESERVED.includes(name) || /^QA(TEST|PROBE)/.test(name)) return { ok: false, name, reason: "This name is reserved" };
  return { ok: true, name };
}

const A = ["PIXEL", "TURBO", "MEGA", "NEO", "RETRO", "ICY", "LUCKY", "SNEAKY", "COSMO", "BLITZ", "FUZZY", "ZIPPY", "NOVA", "MOCHI", "BYTE", "DIZZY"];
const B = ["PANDA", "FOX", "KID", "BEAN", "OWL", "TOAST", "COMET", "GHOST", "DUCK", "NINJA", "PUCK", "YETI", "WAFFLE", "MOOSE", "CAT", "BOLT"];

export function botName(rand, taken) {
  for (let k = 0; k < 20; k++) {
    let n = A[Math.floor(rand() * A.length)] + B[Math.floor(rand() * B.length)];
    if (rand() < 0.4 && n.length <= 8) n += Math.floor(rand() * 90 + 10);
    n = n.slice(0, 10);
    if (!taken.includes(n)) return n;
  }
  return "BOT" + Math.floor(rand() * 900 + 100);
}

export { COLORS, FACES } from "../public/js/looks.js";
