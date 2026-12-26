"""幂等建表与版本记录。"""

from __future__ import annotations

import logging
from pathlib import Path

from backend.config.settings import settings
from backend.db.connection import connect, query_one
from backend.utils.timeutil import utc_now_iso

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 3

_AI_TABLE_V3 = """
CREATE TABLE ai_generations_v3 (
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
"""


def _upgrade(conn, current: int) -> None:
    """按版本递进执行结构升级（只做向前兼容的清理）。"""
    if current < 2:
        # v2：软件化——移除操作日志与站点类设置
        conn.execute("DROP TABLE IF EXISTS audit_logs")
        conn.execute(
            "DELETE FROM settings WHERE key IN "
            "('site_name','site_description','site_footer','maintenance_note','ai_daily_quota','render_concurrency')"
        )
        logger.info("升级到 v2：已移除操作日志与站点设置")
    if current < 3:
        # v3：AI 记录支持对话模式（SQLite 需重建表以更新 CHECK 约束）
        conn.executescript(
            _AI_TABLE_V3
            + "INSERT INTO ai_generations_v3 SELECT * FROM ai_generations;"
            + "DROP TABLE ai_generations;"
            + "ALTER TABLE ai_generations_v3 RENAME TO ai_generations;"
            + "CREATE INDEX IF NOT EXISTS idx_ai_user_created ON ai_generations(user_id, created_at DESC);"
        )
        logger.info("升级到 v3：AI 记录支持对话模式")


def migrate() -> None:
    settings.ensure_dirs()
    schema_path = Path(__file__).with_name("schema.sql")
    sql = schema_path.read_text(encoding="utf-8")
    conn = connect()
    try:
        conn.executescript(sql)
        row = query_one("SELECT MAX(version) AS v FROM schema_version")
        current = int(row["v"]) if row and row["v"] is not None else 0
        if current < SCHEMA_VERSION:
            _upgrade(conn, current)
            conn.execute(
                "INSERT OR REPLACE INTO schema_version(version, applied_at) VALUES (?, ?)",
                (SCHEMA_VERSION, utc_now_iso()),
            )
            conn.commit()
            logger.info("数据库迁移完成，schema_version=%s", SCHEMA_VERSION)
    finally:
        conn.close()
