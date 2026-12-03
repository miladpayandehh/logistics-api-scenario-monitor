PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS samples (
 version TEXT NOT NULL, service TEXT NOT NULL, slot INTEGER NOT NULL,
 grade TEXT NOT NULL CHECK(grade IN ('RUNNING','GOOD','BAD','SLOW','HTTP_OK','BLOCKED','UNVERIFIED')),
 reason TEXT NOT NULL, http INTEGER, elapsed_ms INTEGER, started INTEGER NOT NULL, finished INTEGER,
 PRIMARY KEY(version,service,slot));
CREATE TABLE IF NOT EXISTS orders (
 id TEXT PRIMARY KEY, version TEXT NOT NULL, slot INTEGER NOT NULL,
 barcode TEXT, correlation TEXT NOT NULL UNIQUE, order_id TEXT, contract_id TEXT,
 state TEXT NOT NULL, created INTEGER NOT NULL, updated INTEGER NOT NULL,
 receipt_hash TEXT, receipt_json TEXT, cancel_reserved INTEGER, cancel_http INTEGER, verified_at INTEGER,
 verify_due INTEGER NOT NULL DEFAULT 0, verify_result TEXT, contract_due INTEGER NOT NULL DEFAULT 0,
 contract_checks INTEGER NOT NULL DEFAULT 0, absence_streak INTEGER NOT NULL DEFAULT 0,
 absence_last INTEGER, absence_level INTEGER NOT NULL DEFAULT 0,
 UNIQUE(version,slot));
CREATE INDEX IF NOT EXISTS orders_due ON orders(version,contract_due,verify_due);
CREATE TABLE IF NOT EXISTS quotes (version TEXT,slot INTEGER,quote_id TEXT NOT NULL, PRIMARY KEY(version,slot));
CREATE TABLE IF NOT EXISTS token_cache (id INTEGER PRIMARY KEY CHECK(id=1),cipher BLOB NOT NULL,expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS incidents (version TEXT,service TEXT,last_slot INTEGER,level INTEGER NOT NULL DEFAULT 0,bad INTEGER NOT NULL DEFAULT 0,good INTEGER NOT NULL DEFAULT 0,incident_id TEXT,PRIMARY KEY(version,service));
CREATE TABLE IF NOT EXISTS evaluations (version TEXT,service TEXT,slot INTEGER,grade TEXT NOT NULL,PRIMARY KEY(version,service,slot));
CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY,version TEXT NOT NULL,service TEXT NOT NULL,level TEXT NOT NULL,created INTEGER NOT NULL,message TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS destinations (id TEXT PRIMARY KEY,kind TEXT NOT NULL,address TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS deliveries (event_id TEXT REFERENCES events(id),destination_id TEXT REFERENCES destinations(id),state TEXT NOT NULL DEFAULT 'pending',attempts INTEGER NOT NULL DEFAULT 0,due INTEGER NOT NULL,PRIMARY KEY(event_id,destination_id));
CREATE TABLE IF NOT EXISTS review_batches (id TEXT PRIMARY KEY,created INTEGER NOT NULL,note TEXT NOT NULL,revoked INTEGER);
CREATE TABLE IF NOT EXISTS review_items (batch_id TEXT REFERENCES review_batches(id),order_id TEXT REFERENCES orders(id),PRIMARY KEY(batch_id,order_id));
CREATE TABLE IF NOT EXISTS callback_hints (event_id TEXT PRIMARY KEY,correlation TEXT NOT NULL,received INTEGER NOT NULL,kind TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS verification_attempts (
 id INTEGER PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id), checked INTEGER NOT NULL,
 purpose TEXT NOT NULL, result TEXT NOT NULL, evidence_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS verification_attempts_order ON verification_attempts(order_id,checked);
CREATE TABLE IF NOT EXISTS contract_observations (
 id INTEGER PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id), checked INTEGER NOT NULL,
 result TEXT NOT NULL, http INTEGER NOT NULL, elapsed_ms INTEGER NOT NULL);

