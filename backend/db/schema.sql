PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_version (
  version    INTEGER PRIMARY KEY,
  applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  username     TEXT NOT NULL COLLATE NOCASE UNIQUE,
  email        TEXT COLLATE NOCASE UNIQUE,
  display_name TEXT NOT NULL,
  role         TEXT NOT NULL DEFAULT 'admin' CHECK (role IN ('admin')),
  status       TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active')),
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title          TEXT NOT NULL,
  description    TEXT DEFAULT '',
  score_json     TEXT NOT NULL,
  tempo          INTEGER NOT NULL DEFAULT 96,
  bars           INTEGER NOT NULL DEFAULT 16,
  track_count    INTEGER NOT NULL DEFAULT 1,
  duration_sec   REAL NOT NULL DEFAULT 0,
  instrument_ids TEXT NOT NULL DEFAULT '[]',
  is_template    INTEGER NOT NULL DEFAULT 0,
  version        INTEGER NOT NULL DEFAULT 1,
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_projects_user_updated ON projects(user_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_projects_template ON projects(is_template);

CREATE TABLE IF NOT EXISTS project_versions (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  version    INTEGER NOT NULL,
  title      TEXT NOT NULL,
  score_json TEXT NOT NULL,
  note       TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  UNIQUE (project_id, version)
);
CREATE INDEX IF NOT EXISTS idx_versions_project ON project_versions(project_id, version DESC);

CREATE TABLE IF NOT EXISTS renders (
  id           TEXT PRIMARY KEY,
  user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  project_id   INTEGER REFERENCES projects(id) ON DELETE SET NULL,
  kind         TEXT NOT NULL DEFAULT 'export' CHECK (kind IN ('export','preview')),
  status       TEXT NOT NULL DEFAULT 'pending'
               CHECK (status IN ('pending','running','done','failed','canceled')),
  progress     INTEGER NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
  format       TEXT NOT NULL DEFAULT 'mp3' CHECK (format IN ('wav','mp3')),
  sample_rate  INTEGER NOT NULL DEFAULT 44100,
  score_json   TEXT NOT NULL,
  duration_sec REAL DEFAULT 0,
  file_name    TEXT,
  file_size    INTEGER DEFAULT 0,
  error        TEXT,
  attempts     INTEGER NOT NULL DEFAULT 0,
  created_at   TEXT NOT NULL,
  started_at   TEXT,
  finished_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_renders_user_created ON renders(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_renders_status ON renders(status, created_at);
CREATE INDEX IF NOT EXISTS idx_renders_project ON renders(project_id, created_at DESC);

CREATE TABLE IF NOT EXISTS recordings (
  id            TEXT PRIMARY KEY,
  user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title         TEXT NOT NULL,
  original_name TEXT NOT NULL,
  file_name     TEXT NOT NULL,
  mime          TEXT NOT NULL,
  size_bytes    INTEGER NOT NULL,
  duration_sec  REAL DEFAULT 0,
  created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_recordings_user ON recordings(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS ai_generations (
  id          TEXT PRIMARY KEY,
  user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  mode        TEXT NOT NULL CHECK (mode IN ('compose','variation','harmonize','chat')),
  prompt      TEXT NOT NULL,
  params_json TEXT NOT NULL DEFAULT '{}',
  status      TEXT NOT NULL CHECK (status IN ('success','failed','degraded')),
  provider    TEXT NOT NULL DEFAULT 'none',
  model       TEXT DEFAULT '',
  tokens_in   INTEGER DEFAULT 0,
  tokens_out  INTEGER DEFAULT 0,
  latency_ms  INTEGER DEFAULT 0,
  error       TEXT,
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ai_user_created ON ai_generations(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS ai_chat_messages (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  role       TEXT NOT NULL CHECK (role IN ('user','assistant')),
  content    TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_project ON ai_chat_messages(project_id, id);

CREATE TABLE IF NOT EXISTS settings (
  key        TEXT PRIMARY KEY,
  value      TEXT NOT NULL,
  is_secret  INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS instrument_states (
  instrument_id TEXT PRIMARY KEY,
  enabled       INTEGER NOT NULL DEFAULT 1,
  sort_order    INTEGER NOT NULL DEFAULT 0,
  updated_at    TEXT NOT NULL
);

