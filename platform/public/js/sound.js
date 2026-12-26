// Klang per WebAudio: Effekte + eigene Retro-Synthwave-Musik (keine Audiodateien, keine fremden Songs)
let ac = null, master = null, musicBus = null, sfxBus = null;
let muted = localStorage.getItem("ar_muted") === "1";

function ctx() {
  if (!ac) {
    ac = new (window.AudioContext || window.webkitAudioContext)();
    master = ac.createGain();
    master.gain.value = muted ? 0 : 1;
    master.connect(ac.destination);
    musicBus = ac.createGain(); musicBus.gain.value = 0.45; musicBus.connect(master);
    sfxBus = ac.createGain(); sfxBus.gain.value = 1; sfxBus.connect(master);
  }
  if (ac.state === "suspended") ac.resume();
  return ac;
}

export function isMuted() { return muted; }
export function setMuted(m) {
  muted = m;
  localStorage.setItem("ar_muted", m ? "1" : "0");
  if (master) master.gain.setTargetAtTime(m ? 0 : 1, ac.currentTime, 0.02);
}

// ------------------------------------------------------------------ Bausteine
const NOTE = { C: -9, "C#": -8, D: -7, "D#": -6, E: -5, F: -4, "F#": -3, G: -2, "G#": -1, A: 0, "A#": 1, B: 2 };
function hz(n) {
  if (typeof n === "number") return n;
  const m = n.match(/^([A-G]#?)(\d)$/);
  return 440 * Math.pow(2, (NOTE[m[1]] + (Number(m[2]) - 4) * 12) / 12);
}

function voice(bus, t, freq, dur, { type = "square", vol = 0.1, slide = 0, cutoff = 0, attack = 0.005, release = 0.05 } = {}) {
  const o = ac.createOscillator(), g = ac.createGain();
  o.type = type;
  o.frequency.setValueAtTime(freq, t);
  if (slide) o.frequency.exponentialRampToValueAtTime(Math.max(30, freq + slide), t + dur);
  g.gain.setValueAtTime(0.0001, t);
  g.gain.linearRampToValueAtTime(vol, t + attack);
  g.gain.setValueAtTime(vol, t + Math.max(attack, dur - release));
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  let node = o;
  if (cutoff) {
    const f = ac.createBiquadFilter();
    f.type = "lowpass"; f.frequency.value = cutoff; f.Q.value = 6;
    o.connect(f); node = f;
  }
  node.connect(g).connect(bus);
  o.start(t); o.stop(t + dur + 0.05);
}

let noiseBuf = null;
function noise(bus, t, dur, { vol = 0.1, hp = 6000 } = {}) {
  if (!noiseBuf) {
    noiseBuf = ac.createBuffer(1, ac.sampleRate, ac.sampleRate);
    const d = noiseBuf.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
  }
  const s = ac.createBufferSource(), f = ac.createBiquadFilter(), g = ac.createGain();
  s.buffer = noiseBuf; f.type = "highpass"; f.frequency.value = hp;
  g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  s.connect(f).connect(g).connect(bus);
  s.start(t); s.stop(t + dur + 0.02);
}

function kick(bus, t, vol = 0.5) {
  const o = ac.createOscillator(), g = ac.createGain();
  o.frequency.setValueAtTime(150, t); o.frequency.exponentialRampToValueAtTime(42, t + 0.12);
  g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.22);
  o.connect(g).connect(bus); o.start(t); o.stop(t + 0.25);
}

// ------------------------------------------------------------------ Effekte
function tone(freq, dur, opt = {}) {
  if (muted) return;
  ctx();
  voice(sfxBus, ac.currentTime + (opt.delay || 0), freq, dur, { vol: 0.08, ...opt });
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

// ------------------------------------------------------------------ Musik
// Eigene Kompositionen in a-Moll. 16 Schritte pro Takt; "." = Pause.
const CHORDS = {
  Am: ["A", "C", "E"], F: ["F", "A", "C"], C: ["C", "E", "G"], G: ["G", "B", "D"], Em: ["E", "G", "B"], Dm: ["D", "F", "A"], E: ["E", "G#", "B"],
};

const SONGS = {
  // Warteraum: eingaengige Hook-Melodie (Frage-Antwort), federnder Groove
  lobby: {
    bpm: 112,
    bars: ["Am", "F", "C", "G", "Am", "F", "Dm", "E"],
    lead: [
      "E5 . E5 . A5 . G5 E5 . . C5 . D5 . E5 .",
      "F5 . E5 . C5 . . . A4 . C5 . . . . .",
      "E5 . E5 . G5 . A5 G5 . . E5 . D5 . C5 .",
      "D5 . . . B4 . . . G4 . A4 . B4 . D5 .",
      "E5 . E5 . A5 . G5 E5 . . C5 . D5 . E5 .",
      "F5 . E5 . C5 . . . A4 . C5 . F5 . A5 .",
      "G5 . F5 . E5 . D5 . F5 . E5 . D5 . C5 .",
      "B4 . . . G#4 . B4 . E5 . . . . . . .",
    ],
    drums: { kick: "x.....x...x.....", snare: "....x.......x...", hat: "..x...x...x...xx" },
    arp: { oct: 4, pattern: [0, 1, 2, 1, 0, 1, 2, 1, 0, 1, 2, 1, 0, 1, 2, 3], type: "triangle", vol: 0.045, len: 0.12 },
    bass: { pattern: "x..x..x.x..x..x.", type: "sawtooth", vol: 0.11, cutoff: 600 },
  },
  // Spiel: treibender Synthwave mit Lead-Melodie
  game: {
    bpm: 132,
    bars: ["Am", "F", "C", "G", "Am", "F", "G", "E"],
    lead: [
      "A4 . . C5 . E5 . D5 . C5 . . B4 . C5 .",
      "A4 . . . . . F4 . A4 . C5 . A4 . . .",
      "G4 . . C5 . E5 . G5 . E5 . . D5 . C5 .",
      "B4 . . . D5 . . G4 . B4 . D5 . G5 . .",
      "A4 . . C5 . E5 . A5 . G5 . E5 . C5 . .",
      "F5 . . E5 . C5 . A4 . C5 . F5 . E5 . .",
      "D5 . . B4 . G4 . B4 . D5 . G5 . F5 . .",
      "E5 . . . B4 . G#4 . E4 . G#4 . B4 . E5 .",
    ],
    drums: { kick: "x...x...x...x...", snare: "....x.......x...", hat: "x.x.x.x.x.x.x.xx" },
    arp: { oct: 5, pattern: [0, 2, 1, 2, 0, 2, 1, 2, 0, 2, 1, 2, 0, 2, 1, 2], type: "square", vol: 0.025, len: 0.09 },
    bass: { pattern: "x.xxx.xxx.xxx.xx", type: "sawtooth", vol: 0.12, cutoff: 700, octJump: true },
  },
};

function parseLead(line) { return line.split(/\s+/); }

let current = null;   // { name, timer, step, next }

function playStep(song, leads, stepDur, step, t) {
  const i = step % 16, bar = Math.floor(step / 16) % song.bars.length;
  const chord = CHORDS[song.bars[bar]];
  const root = chord[0];
  const d = song.drums;
  if (d.kick[i] === "x") kick(musicBus, t, 0.45);
  if (d.snare[i] === "x") { noise(musicBus, t, 0.16, { vol: 0.16, hp: 1800 }); voice(musicBus, t, 190, 0.08, { type: "triangle", vol: 0.12 }); }
  if (d.hat[i] === "x") noise(musicBus, t, 0.04, { vol: 0.05, hp: 8000 });
  if (song.bass.pattern[i] === "x") {
    const oct = song.bass.octJump && i % 4 === 2 ? 2 : 1;
    voice(musicBus, t, hz(root + "2") * oct, stepDur * 0.9, { type: song.bass.type, vol: song.bass.vol, cutoff: song.bass.cutoff });
  }
  const a = song.arp;
  const notes = [...chord.map((n) => n + a.oct), chord[0] + (a.oct + 1)];
  voice(musicBus, t, hz(notes[a.pattern[i] % notes.length]), a.len, { type: a.type, vol: a.vol });
  if (leads) {
    const tok = leads[bar][i];
    if (tok && tok !== ".") {
      let len = 1;
      while (i + len < 16 && leads[bar][i + len] === ".") len++;
      const dur = Math.min(len, 4) * stepDur * 0.95;
      voice(musicBus, t, hz(tok), dur, { type: "square", vol: 0.055, release: 0.08 });
      voice(musicBus, t + 0.012, hz(tok) * 1.004, dur, { type: "sawtooth", vol: 0.025, cutoff: 2600 });
    }
  }
}

function prepare(name) {
  const song = SONGS[name];
  return { song, stepDur: 60 / song.bpm / 4, leads: song.lead && song.lead.map(parseLead) };
}

export function music(name) {
  if (current?.name === name) return;
  stopMusic();
  if (!name || !SONGS[name]) return;
  try { ctx(); } catch { return; }
  const { song, stepDur, leads } = prepare(name);
  const st = { name, step: 0, next: ac.currentTime + 0.1 };
  st.timer = setInterval(() => {
    while (st.next < ac.currentTime + 0.25) {
      playStep(song, leads, stepDur, st.step, st.next);
      st.step++;
      st.next += stepDur;
    }
  }, 40);
  current = st;
}

export function stopMusic() {
  if (current) clearInterval(current.timer);
  current = null;
}

// Vorschau: Song offline als Audio rendern (fuer Tests / Hoerproben)
export async function renderOffline(name, seconds) {
  const sr = 44100;
  const saved = [ac, master, musicBus, sfxBus];
  ac = new OfflineAudioContext(1, sr * seconds, sr);
  master = ac.createGain(); master.connect(ac.destination);
  musicBus = ac.createGain(); musicBus.gain.value = 0.45; musicBus.connect(master);
  const { song, stepDur, leads } = prepare(name);
  for (let k = 0, t = 0.05; t < seconds - 0.3; k++, t += stepDur) playStep(song, leads, stepDur, k, t);
  const buf = await ac.startRendering();
  [ac, master, musicBus, sfxBus] = saved;
  return buf.getChannelData(0);
}
