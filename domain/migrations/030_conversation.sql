CREATE TABLE IF NOT EXISTS sessions (
  session TEXT PRIMARY KEY,
  member TEXT NOT NULL REFERENCES reader_accounts(member),
  cabinet TEXT NOT NULL REFERENCES cabinets(cabinet),
  grant_revision INTEGER NOT NULL,
  expires INTEGER NOT NULL,
  next_turn INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS turns (
  session TEXT NOT NULL REFERENCES sessions(session),
  turn INTEGER NOT NULL,
  question TEXT NOT NULL,
  issued INTEGER NOT NULL,
  reason TEXT NOT NULL,
  PRIMARY KEY(session,turn)
);
CREATE TABLE IF NOT EXISTS consultation_resets (
  session TEXT NOT NULL REFERENCES sessions(session),
  first_turn INTEGER NOT NULL,
  reset_at INTEGER NOT NULL,
  PRIMARY KEY(session,first_turn)
);
