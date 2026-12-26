// Simulierter Durchschnittsspieler gegen 3 Bots: 200 ms Reaktionszeit, ungenaues Zielen.
import { SumoGame, CX, CY, FPS } from "../public/js/sumo.js";
export function humanRun(seed, botSkill = () => 0.6) {
  const r = Math.random; let s = seed;
  const rnd = () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
  const g = new SumoGame(seed, [null, { skill: botSkill(rnd) }, { skill: botSkill(rnd) }, { skill: botSkill(rnd) }]);
  const hist = [];
  while (!g.over) {
    hist.push(g.pucks.map((p) => ({ x: p.x, y: p.y, alive: p.alive })));
    const view = hist[Math.max(0, hist.length - 1 - 6)];   // 200 ms alt
    const me = view[0], rad = g.radius;
    let tx = CX, ty = CY, dash = false;
    const d = Math.hypot(me.x - CX, me.y - CY);
    if (d < rad - 25) {
      const en = view.map((q, i) => ({ ...q, i })).filter((q) => q.i && q.alive)
        .sort((a, b) => Math.hypot(a.x - me.x, a.y - me.y) - Math.hypot(b.x - me.x, b.y - me.y))[0];
      if (en) {
        const ed = Math.hypot(en.x - me.x, en.y - me.y);
        tx = (CX + en.x) / 2; ty = (CY + en.y) / 2;
        if (ed < 32 && Math.hypot(en.x - CX, en.y - CY) > d && rnd() < 0.15) { tx = en.x; ty = en.y; dash = true; }
      }
    }
    let ux = tx - me.x, uy = ty - me.y; const ud = Math.hypot(ux, uy) || 1;
    const err = (rnd() - 0.5) * 0.6, c = Math.cos(err), sn = Math.sin(err);
    ux /= ud; uy /= ud; [ux, uy] = [ux * c - uy * sn, ux * sn + uy * c];
    const k = Math.min(1, ud / 15);
    g.setInput(0, ux * k, uy * k, dash);
    g.step();
  }
  return { place: g.ranking.indexOf(0) + 1, alive: (g.pucks[0].fall ?? g.f) / FPS };
}
export function stats(n = 300, botSkill) {
  const places = [0, 0, 0, 0]; let surv = 0;
  for (let i = 1; i <= n; i++) { const r = humanRun(i * 7919, botSkill); places[r.place - 1]++; surv += r.alive; }
  return { win: (places[0] / n * 100).toFixed(0) + "%", places, survive: (surv / n).toFixed(1) + "s" };
}
if (process.argv[1]?.endsWith("human.mjs")) console.log(stats(300, (r) => 0.35 + r() * 0.5));
