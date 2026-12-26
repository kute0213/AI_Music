"""SQLite 连接管理：WAL、外键、行工厂、事务上下文。"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

from backend.config.settings import settings


def connect() -> sqlite3.Connection:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(settings.db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """自动提交/回滚并关闭连接。"""
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query_all(sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
    conn = connect()
    try:
        rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def query_one(sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
    conn = connect()
    try:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def execute(sql: str, params: tuple | list = ()) -> int:
    """执行写操作，返回 lastrowid（无则返回影响行数）。"""
    with transaction() as conn:
        cursor = conn.execute(sql, params)
        if cursor.lastrowid:
            return int(cursor.lastrowid)
        return cursor.rowcount


def execute_rowcount(sql: str, params: tuple | list = ()) -> int:
    with transaction() as conn:
        cursor = conn.execute(sql, params)
        return int(cursor.rowcount)


def scalar(sql: str, params: tuple | list = (), default: Any = 0) -> Any:
    conn = connect()
    try:
        row = conn.execute(sql, params).fetchone()
        if row is None:
            return default
        value = row[0]
        return default if value is None else value
    finally:
        conn.close()
