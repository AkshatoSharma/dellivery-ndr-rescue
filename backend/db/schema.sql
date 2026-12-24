CREATE TABLE IF NOT EXISTS shipments (
  awb TEXT PRIMARY KEY, ndr_id TEXT, brand TEXT, reason TEXT, attempt_no INTEGER, attempted_at TEXT,
  cod INTEGER, item TEXT, name TEXT, phone TEXT, language TEXT, address TEXT,
  source TEXT NOT NULL,                    -- live | demo | eval
  status TEXT NOT NULL DEFAULT 'new',      -- new | talking | needs_person | with_desk | booked | updated | returned | closed | opted_out
  note TEXT NOT NULL DEFAULT '', status_at TEXT NOT NULL, conversation_id TEXT);
CREATE INDEX IF NOT EXISTS shipments_status ON shipments(status, source);

CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY, awb TEXT NOT NULL, tms_key TEXT NOT NULL, source TEXT NOT NULL,
  status TEXT NOT NULL, state TEXT NOT NULL, token TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL,
  first_message_at TEXT, last_out_at TEXT, last_in_at TEXT, resolved_at TEXT, booked_at TEXT);

CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL, sender TEXT NOT NULL,   -- customer | agent | desk
  text TEXT NOT NULL, at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS messages_conv ON messages(conversation_id);

CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, awb TEXT NOT NULL, conversation_id TEXT, kind TEXT NOT NULL,
  detail TEXT NOT NULL, at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_awb ON events(awb);

-- Every TMS write is recorded here before it is sent, so a crash cannot lose or repeat it.
CREATE TABLE IF NOT EXISTS tms_writes (
  id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL, awb TEXT NOT NULL, action TEXT NOT NULL,
  decision TEXT NOT NULL, status TEXT NOT NULL, rounds INTEGER NOT NULL DEFAULT 0, at TEXT NOT NULL,
  UNIQUE (decision, action));

CREATE TABLE IF NOT EXISTS opt_outs (scope TEXT PRIMARY KEY, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS brands (name TEXT PRIMARY KEY, config TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, password TEXT NOT NULL, role TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, subject TEXT NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS llm_usage (
  id INTEGER PRIMARY KEY, conversation_id TEXT, input_tokens INTEGER, output_tokens INTEGER,
  ok INTEGER, ms INTEGER, at TEXT NOT NULL);
