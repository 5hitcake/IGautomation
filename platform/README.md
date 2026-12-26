# ARCADE RIVALS – Online-Plattform (Prototyp)

Browser-Minispiele, bei denen echte Spieler gegeneinander antreten. Prototyp mit **SUMO ICE**.

- **Ablauf:** Name + Aussehen wählen (gespeichert im Gerät, kein Konto) → Lobby mit 4 Plätzen, 30 s Countdown
  (bei 4 Spielern sofort) → leere Plätze werden mit Bots (🤖, Zufallsnamen) aufgefüllt → Spiel → Punkte.
- **Punkte:** Platz 1/2/3/4 = 10/5/2/0, doppelt, wenn mindestens zwei echte Spieler in der Runde sind.
  Ranglisten Heute / Woche / Gesamt (deutsche Zeit). `?public=1` liefert nur Spieler, die dem Posten zugestimmt haben.
- **Technik:** Cloudflare Worker + Durable Objects (Matchmaker, ein `Room` pro Runde, Server rechnet das Spiel mit 30 Ticks/s)
  + D1 (Profile, Ergebnisse). Spiellogik `public/js/sumo.js` wird von Server und Browser geteilt.
- **Steuerung:** Handy: irgendwo ziehen = lenken, DASH-Knopf = rammen. PC: Pfeile/WASD + Leertaste.

## Lokal starten

```bash
cd platform
npm install
npm run dev            # http://localhost:8787  (kürzere Lobby: npx wrangler dev --var LOBBY_SECONDS:8)
npm test               # Simulationstests
```

## Vor dem öffentlichen Start

- D1-Datenbank anlegen (`wrangler d1 create arcade-rivals`), ID in `wrangler.toml` eintragen, Migration remote anwenden
- Impressum in `public/legal.html` ausfüllen
- Deploy-Workflow (GitHub Actions) mit dem Cloudflare-Token
