CREATE TABLE IF NOT EXISTS reader_accounts (
  member TEXT PRIMARY KEY,
  verifier TEXT NOT NULL,
  disabled INTEGER NOT NULL DEFAULT 0 CHECK(disabled IN (0,1))
);
CREATE TABLE IF NOT EXISTS cabinet_grants (
  member TEXT NOT NULL REFERENCES reader_accounts(member),
  cabinet TEXT NOT NULL REFERENCES cabinets(cabinet),
  revision INTEGER NOT NULL CHECK(revision > 0),
  start INTEGER NOT NULL,
  expiry INTEGER NOT NULL CHECK(expiry > start),
  closed INTEGER NOT NULL DEFAULT 0 CHECK(closed IN (0,1)),
  PRIMARY KEY(member,cabinet)
);
CREATE INDEX IF NOT EXISTS grants_by_cabinet ON cabinet_grants(cabinet,expiry);
CREATE TABLE IF NOT EXISTS grant_audit (
  member TEXT NOT NULL,
  cabinet TEXT NOT NULL,
  revision INTEGER NOT NULL,
  action TEXT NOT NULL CHECK(action IN ('grant','revoke','disable','rotate')),
  effective_at INTEGER NOT NULL,
  recorded_at INTEGER NOT NULL,
  PRIMARY KEY(member,cabinet,revision),
  FOREIGN KEY(member,cabinet) REFERENCES cabinet_grants(member,cabinet)
);
