// Simulierter Durchschnitts-Mensch fuer LIGHT SNAKES: lenkt vernuenftig, reagiert aber nur alle
// ~170 ms (5 Frames) und manchmal zu spaet. Gegner: drei Bots mit der Staerke wie im echten Raum.
import { SnakeGame, FPS } from "../public/js/snakes.js";
import { botSkill } from "../public/js/games.js";
import { rng } from "../public/js/sumo.js";

import { DIRS, COLS } from "../public/js/snakes.js";

// schaut ein paar Felder voraus (wie ein Mensch, der die Wand kommen sieht) und waehlt die groessere Flaeche
function human(g, s, H) {
  const { lab, sizes } = g.label();
  let best = -1e9, bestD = s.d;
  for (const turn of [0, -1, 1]) {
    const nd = (s.d + turn + 4) % 4;
    const nx = s.x + DIRS[nd][0], ny = s.y + DIRS[nd][1];
    if (!g.free(nx, ny)) continue;
    let run = 1;
    while (run < 6 && g.free(s.x + DIRS[nd][0] * (run + 1), s.y + DIRS[nd][1] * (run + 1))) run++;
    const score = Math.min(sizes[lab[ny * COLS + nx]], 250) + run * 8 - Math.abs(turn) * 2 + H.random() * 30;
    if (score > best) { best = score; bestD = nd; }
  }
  return bestD;
}

export function stats(n = 300, react = 5) {
  let wins = 0, last = 0, secs = 0;
  for (let seed = 1; seed <= n; seed++) {
    const R = rng(seed * 7 + 1), H = rng(seed * 13 + 5);
    const g = new SnakeGame(seed, [null, ...[1, 2, 3].map(() => ({ skill: botSkill("snakes", R.random) }))]);
    let wait = 0;
    while (!g.over) {
      if (--wait <= 0 && g.sn[0].alive) {
        wait = react + Math.floor(H.random() * 3);
        g.input(0, { d: human(g, g.sn[0], H), b: H.random() < 0.02 ? 1 : 0 });
      }
      g.step();
    }
    if (g.ranking[0] === 0) wins++;
    if (g.ranking[3] === 0) last++;
    secs += g.f / FPS;
  }
  return { win: wins / n, last: last / n, secs: secs / n };
}

if (import.meta.url === `file://${process.argv[1]}`) console.log(stats(), stats(300, 8));
