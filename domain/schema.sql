CREATE TABLE IF NOT EXISTS cabinets (
  cabinet TEXT PRIMARY KEY,
  chapter TEXT NOT NULL UNIQUE,
  label TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS minutes (
  minute TEXT PRIMARY KEY,
  cabinet TEXT NOT NULL REFERENCES cabinets(cabinet),
  heading TEXT NOT NULL,
  topic TEXT NOT NULL,
  head INTEGER NOT NULL DEFAULT 0 CHECK(head >= 0),
  withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1))
);
CREATE TABLE IF NOT EXISTS editions (
  minute TEXT NOT NULL REFERENCES minutes(minute),
  revision INTEGER NOT NULL CHECK(revision > 0),
  digest TEXT NOT NULL,
  issued INTEGER NOT NULL,
  PRIMARY KEY(minute, revision)
);
CREATE TABLE IF NOT EXISTS paragraphs (
  minute TEXT NOT NULL,
  revision INTEGER NOT NULL,
  page INTEGER NOT NULL CHECK(page > 0),
  parcel INTEGER NOT NULL CHECK(parcel > 0),
  body TEXT NOT NULL,
  PRIMARY KEY(minute,revision,page,parcel),
  FOREIGN KEY(minute,revision) REFERENCES editions(minute,revision)
);
