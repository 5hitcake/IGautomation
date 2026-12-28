// Grobe Fairness-Schaetzung fuer LAVA CLIMB: schwacher, traeger "Mensch"-Bot (Staerke 0.2, laengere
// Pausen auf jeder Plattform) gegen drei Bots mit der echten Staerke-Spanne.
import { LavaGame, FPS } from "../public/js/lavaclimb.js";
import { botSkill } from "../public/js/games.js";
import { rng } from "../public/js/sumo.js";

export function stats(n = 120) {
  let wins = 0, secs = 0;
  for (let seed = 1; seed <= n; seed++) {
    const R = rng(seed * 11 + 3);
    const g = new LavaGame(seed, [{ skill: 0.2 }, ...[1, 2, 3].map(() => ({ skill: botSkill("lavaclimb", R.random) }))]);
    const me = g.pl[0];
    let wasOn = true;
    while (!g.over) {
      const on = me.on !== null;
      if (on && !wasOn) me.wait += 3;   // Mensch braucht nach der Landung etwas laenger
      wasOn = on;
      g.step();
    }
    if (g.ranking[0] === 0) wins++;
    secs += g.f / FPS;
  }
  return { win: wins / n, secs: secs / n };
}

if (import.meta.url === `file://${process.argv[1]}`) { const t = Date.now(); console.log(stats(), Date.now() - t, "ms"); }
