// Simulierter Durchschnitts-Mensch fuer QUAD PONG: schaetzt den Treffpunkt wie ein mittelmaessiger Bot,
// reagiert aber nur alle ~250 ms neu und etwas ungenauer. Seine Positionen kommen wie im echten Netz
// verspaetet beim Server an (LAG Frames), damit die Netz-Toleranzen fair mitgetestet werden.
import { PongGame, FPS, PAD_SPEED, HUMAN_PAD, clampPad } from "../public/js/quadpong.js";
import { botSkill } from "../public/js/games.js";
import { rng } from "../public/js/sumo.js";

const LAG = 3;   // ~100 ms vom Handy bis zum Server

export function stats(n = 200, skill = 0.35) {
  let wins = 0, last = 0, secs = 0;
  for (let seed = 1; seed <= n; seed++) {
    const R = rng(seed * 7 + 1);
    const g = new PongGame(seed, [null, ...[1, 2, 3].map(() => ({ skill: botSkill("quadpong", R.random) }))]);
    const me = g.pl[0];
    const queue = [];
    let want = me.target, mine = me.pad;   // mine = Schlaeger im Handy (bewegt sich wie im Browser)
    while (!g.over) {
      if (me.alive) {
        const save = me.target;
        me.target = want;
        g.bots[0] = { skill };
        g.botThink(me);
        g.bots[0] = null;
        want = me.target;
        me.target = save;
        const step = PAD_SPEED * HUMAN_PAD / FPS;
        mine = clampPad(mine + Math.max(-step, Math.min(step, want - mine)));
        queue.push([g.f + LAG, mine]);
        me.smashReq = false;
        while (queue.length && queue[0][0] <= g.f) g.input(0, { p: queue.shift()[1] });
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
