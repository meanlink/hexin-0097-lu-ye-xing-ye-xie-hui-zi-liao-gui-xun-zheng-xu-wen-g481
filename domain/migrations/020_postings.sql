CREATE TABLE IF NOT EXISTS concordance (
  term TEXT NOT NULL,
  minute TEXT NOT NULL,
  revision INTEGER NOT NULL,
  page INTEGER NOT NULL,
  parcel INTEGER NOT NULL,
  frequency INTEGER NOT NULL CHECK(frequency > 0),
  PRIMARY KEY(term,minute,revision,page,parcel),
  FOREIGN KEY(minute,revision,page,parcel) REFERENCES paragraphs(minute,revision,page,parcel)
);
CREATE INDEX IF NOT EXISTS postings_by_document ON concordance(minute,revision);
CREATE TABLE IF NOT EXISTS cabinet_glossary (
  cabinet TEXT NOT NULL REFERENCES cabinets(cabinet),
  spelling TEXT NOT NULL,
  expansion TEXT NOT NULL,
  revision INTEGER NOT NULL CHECK(revision > 0),
  retired INTEGER NOT NULL CHECK(retired IN (0,1)),
  PRIMARY KEY(cabinet,spelling)
);
