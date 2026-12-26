-- Profile (nur Name + Aussehen, kein Passwort/keine E-Mail) und Ergebnisse je Runde
CREATE TABLE players (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL UNIQUE COLLATE NOCASE,
  token_hash TEXT NOT NULL,
  color INTEGER NOT NULL DEFAULT 0,
  face INTEGER NOT NULL DEFAULT 0,
  public_ok INTEGER NOT NULL DEFAULT 0,   -- darf in geposteten Ranglisten erscheinen
  created_at INTEGER NOT NULL
);
CREATE TABLE results (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  match_id TEXT NOT NULL,
  player_id TEXT NOT NULL REFERENCES players(id),
  place INTEGER NOT NULL,
  points INTEGER NOT NULL,
  humans INTEGER NOT NULL,
  day TEXT NOT NULL,
  week TEXT NOT NULL,
  played_at INTEGER NOT NULL
);
CREATE INDEX results_day ON results(day);
CREATE INDEX results_week ON results(week);
CREATE INDEX results_player ON results(player_id);
