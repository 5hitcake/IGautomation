// Mjölnir Lost online ranking: a Cloudflare Worker in front of a D1 database (binding DB).
//   GET  /scores  -> the top 10 [{ name, score, realm, won, created_at }]
//   POST /scores  { name, score, realm, won } -> adds one entry
// Names are 1-16 plain characters, scores whole numbers up to 99,999,999, and each sender
// (a salted hash of the IP address, never the address itself) may add one entry every 20 seconds.
const CORS = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'GET, POST, OPTIONS', 'Access-Control-Allow-Headers': 'Content-Type' };
const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json; charset=utf-8', ...CORS } });
const MAX_SCORE = 99999999, MAX_REALM = 11, GAP_S = 20;

async function senderId(req) {
  const ip = req.headers.get('CF-Connecting-IP') || 'unknown';
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('mjolnir-ranking:' + ip));
  return [...new Uint8Array(buf)].slice(0, 12).map(b => b.toString(16).padStart(2, '0')).join('');
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
    if (url.pathname !== '/scores') return json({ error: 'not found' }, 404);
    if (req.method === 'GET') {
      const { results } = await env.DB.prepare('SELECT name, score, realm, won, created_at FROM scores ORDER BY score DESC, id ASC LIMIT 10').all();
      return json(results.map(r => ({ ...r, won: !!r.won })));
    }
    if (req.method !== 'POST') return json({ error: 'method not allowed' }, 405);
    let b; try { b = await req.json(); } catch (e) { return json({ error: 'bad json' }, 400); }
    const name = String(b && b.name || '').replace(/[\u0000-\u001f\u007f<>]/g, '').trim().slice(0, 16);
    const score = Number(b && b.score), realm = Number(b && b.realm);
    if (!name) return json({ error: 'name missing' }, 400);
    if (!Number.isInteger(score) || score < 0 || score > MAX_SCORE) return json({ error: 'bad score' }, 400);
    if (!Number.isInteger(realm) || realm < 0 || realm > MAX_REALM) return json({ error: 'bad realm' }, 400);
    const sender = await senderId(req);
    const recent = await env.DB.prepare("SELECT 1 FROM scores WHERE sender = ? AND created_at > strftime('%Y-%m-%dT%H:%M:%SZ','now', ?) LIMIT 1").bind(sender, `-${GAP_S} seconds`).first();
    if (recent) return json({ error: 'too fast, try again in a moment' }, 429);
    await env.DB.prepare('INSERT INTO scores (name, score, realm, won, sender) VALUES (?, ?, ?, ?, ?)').bind(name, score, realm, b.won ? 1 : 0, sender).run();
    return json({ ok: true }, 201);
  }
};
