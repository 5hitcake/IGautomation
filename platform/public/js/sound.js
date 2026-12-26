// Kleine Chiptune-Effekte per WebAudio (keine Audiodateien noetig)
let ac = null;
let muted = localStorage.getItem("ar_muted") === "1";

export function isMuted() { return muted; }
export function setMuted(m) { muted = m; localStorage.setItem("ar_muted", m ? "1" : "0"); }

function tone(freq, dur, { type = "square", vol = 0.08, slide = 0, delay = 0 } = {}) {
  if (muted) return;
  ac ||= new (window.AudioContext || window.webkitAudioContext)();
  if (ac.state === "suspended") ac.resume();
  const t = ac.currentTime + delay;
  const o = ac.createOscillator(), g = ac.createGain();
  o.type = type;
  o.frequency.setValueAtTime(freq, t);
  if (slide) o.frequency.exponentialRampToValueAtTime(Math.max(30, freq + slide), t + dur);
  g.gain.setValueAtTime(vol, t);
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  o.connect(g).connect(ac.destination);
  o.start(t);
  o.stop(t + dur + 0.02);
}

const SFX = {
  count: () => tone(440, 0.12),
  go: () => tone(880, 0.3),
  join: () => { tone(660, 0.06); tone(990, 0.08, { delay: 0.06 }); },
  dash: () => tone(300, 0.12, { slide: 500, type: "sawtooth", vol: 0.05 }),
  hit: () => tone(140, 0.08, { type: "triangle", vol: 0.12 }),
  power: () => [523, 659, 784, 1047].forEach((f, k) => tone(f, 0.08, { delay: k * 0.05 })),
  splash: () => tone(600, 0.35, { slide: -480, type: "triangle", vol: 0.1 }),
  lose: () => [392, 330, 262].forEach((f, k) => tone(f, 0.18, { delay: k * 0.16, type: "triangle", vol: 0.12 })),
  win: () => [523, 659, 784, 1047, 784, 1047].forEach((f, k) => tone(f, 0.14, { delay: k * 0.11 })),
  end: () => [392, 523, 659].forEach((f, k) => tone(f, 0.14, { delay: k * 0.11 })),
};

export function sfx(name) { try { SFX[name]?.(); } catch { /* kein Audio */ } }
