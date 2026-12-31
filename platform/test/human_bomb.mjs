// Grobe Fairness-Schaetzung fuer BOMB GRID: ein schwacher, langsamer reagierender "Mensch"-Bot
// (Staerke 0.25, ~120 ms laengere Denkpause) gegen drei Bots mit der echten Staerke-Spanne.
import { BombGame, FPS } from "../public/js/bombgrid.js";
import { botSkill } from "../public/js/games.js";
import { rng } from "../public/js/sumo.js";

export function stats(n = 150) {
  let wins = 0, last = 0, secs = 0;
  for (let seed = 1; seed <= n; seed++) {
    const R = rng(seed * 7 + 1);
    const g = new BombGame(seed, [{ skill: 0.25 }, ...[1, 2, 3].map(() => ({ skill: botSkill("bombgrid", R.random) }))]);
    const me = g.pl[0];
    let prevThink = 0;
    while (!g.over) {
      if (me.think > prevThink) me.think += 3;
      g.step();
      prevThink = me.think;
    }
    if (g.ranking[0] === 0) wins++;
    if (g.ranking[3] === 0) last++;
    secs += g.f / FPS;
  }
  return { win: wins / n, last: last / n, secs: secs / n };
}

if (import.meta.url === `file://${process.argv[1]}`) { const t = Date.now(); console.log(stats(), Date.now() - t, "ms"); }
