// Simulierter Durchschnitts-Mensch fuer BLOCK STACK: legt Steine ordentlich, braucht aber ~1 s pro Stein
// und laesst sie hart fallen. Gegner: drei Bots mit der Staerke wie im echten Raum.
import { BlockGame, FPS } from "../public/js/blockstack.js";
import { botSkill } from "../public/js/games.js";
import { rng } from "../public/js/sumo.js";

export function stats(n = 300, think = 30) {
  let wins = 0, last = 0, secs = 0;
  for (let seed = 1; seed <= n; seed++) {
    const R = rng(seed * 7 + 1), H = rng(seed * 13 + 5);
    const g = new BlockGame(seed, [{ skill: 0.5, human: true }, ...[1, 2, 3].map(() => ({ skill: botSkill("blockstack", R.random) }))]);
    const orig = g.botStep.bind(g);
    g.botStep = (p) => {
      if (p.i !== 0) return orig(p);
      if (!p.plan) { orig(p); p.wait = think + Math.floor(H.random() * 12); return; }   // Ueberlegen
      if (p.done) return;
      if (p.wait-- > 0) return;
      p.wait = 3;
      const pc = p.pc, pl = p.plan;
      if (++p.tries < 14) {
        if (pc.rot !== pl.rot) { p.queue.push("cw"); return; }
        if (pc.x !== pl.x) { p.queue.push(pc.x < pl.x ? "r" : "l"); return; }
      }
      p.done = true;
      p.queue.push("h");
    };
    while (!g.over) g.step();
    if (g.ranking[0] === 0) wins++;
    if (g.ranking[3] === 0) last++;
    secs += g.f / FPS;
  }
  return { win: wins / n, last: last / n, secs: secs / n };
}

if (import.meta.url === `file://${process.argv[1]}`) console.log(stats(), stats(120, 45));
