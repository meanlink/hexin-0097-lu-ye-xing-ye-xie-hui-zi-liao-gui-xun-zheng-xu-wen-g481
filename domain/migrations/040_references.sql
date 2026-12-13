CREATE TABLE IF NOT EXISTS references_issued (
  reference TEXT PRIMARY KEY,
  session TEXT NOT NULL,
  turn INTEGER NOT NULL,
  minute TEXT NOT NULL,
  revision INTEGER NOT NULL,
  page INTEGER NOT NULL,
  parcel INTEGER NOT NULL,
  excerpt TEXT NOT NULL,
  UNIQUE(session,turn,minute,revision,page,parcel),
  FOREIGN KEY(session,turn) REFERENCES turns(session,turn),
  FOREIGN KEY(minute,revision,page,parcel) REFERENCES paragraphs(minute,revision,page,parcel)
);
CREATE INDEX IF NOT EXISTS references_by_turn ON references_issued(session,turn);
CREATE TABLE IF NOT EXISTS reference_bookmarks (
  reference TEXT NOT NULL REFERENCES references_issued(reference),
  name TEXT NOT NULL,
  noted INTEGER NOT NULL,
  PRIMARY KEY(reference,name)
);
