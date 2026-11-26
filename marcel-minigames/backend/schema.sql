CREATE TABLE IF NOT EXISTS results (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  game_id TEXT NOT NULL,
  won INTEGER NOT NULL,
  difficulty TEXT,
  lives_left INTEGER,
  cleared INTEGER,
  safe_total INTEGER,
  joker_used INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  template_id TEXT,
  player_alias TEXT,
  session_id TEXT,
  duration_s INTEGER
);

CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  result_id INTEGER,
  building_id INTEGER NOT NULL,
  action TEXT NOT NULL,
  click_index INTEGER,
  created_at TEXT NOT NULL,
  FOREIGN KEY (result_id) REFERENCES results(id)
);
