// Simulierter Durchschnitts-Mensch fuer QUAD PONG: schaetzt den Treffpunkt wie ein mittelmaessiger Bot,
// reagiert aber nur alle ~250 ms neu und etwas ungenauer.
import { PongGame, FPS } from "../public/js/quadpong.js";
import { botSkill } from "../public/js/games.js";
import { rng } from "../public/js/sumo.js";

export function stats(n = 200, skill = 0.35) {
  let wins = 0, last = 0, secs = 0;
  for (let seed = 1; seed <= n; seed++) {
    const R = rng(seed * 7 + 1);
    const g = new PongGame(seed, [null, ...[1, 2, 3].map(() => ({ skill: botSkill("quadpong", R.random) }))]);
    const me = g.pl[0];
    while (!g.over) {
      if (me.alive) {
        const save = me.target;
        g.bots[0] = { skill };
        g.botThink(me);
        g.bots[0] = null;
        if (me.target !== save) g.input(0, { p: me.target });
        me.smashReq = false;
      }
      g.step();
    }
    if (g.ranking[0] === 0) wins++;
    if (g.ranking[3] === 0) last++;
    secs += g.f / FPS;
  }
  return { win: wins / n, last: last / n, secs: secs / n };
}

if (import.meta.url === `file://${process.argv[1]}`) console.log(stats(), stats(200, 0.2));
