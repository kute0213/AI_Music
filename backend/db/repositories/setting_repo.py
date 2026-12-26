"""设置与乐器状态仓储。"""

from __future__ import annotations

from typing import Any

from backend.db.connection import execute, query_all, query_one
from backend.utils.timeutil import utc_now_iso


def ensure_defaults(defaults: dict[str, tuple[str, int]]) -> None:
    """defaults: key -> (value, is_secret)。已存在的键不覆盖。"""
    now = utc_now_iso()
    for key, (value, is_secret) in defaults.items():
        existing = query_one("SELECT key FROM settings WHERE key = ?", (key,))
        if existing is None:
            execute(
                "INSERT INTO settings (key, value, is_secret, updated_at) VALUES (?, ?, ?, ?)",
                (key, value, is_secret, now),
            )


def get_all(include_secret: bool = True) -> dict[str, Any]:
    rows = query_all("SELECT key, value, is_secret FROM settings ORDER BY key")
    result: dict[str, Any] = {}
    for row in rows:
        if row["is_secret"] and not include_secret:
            continue
        result[row["key"]] = {"value": row["value"], "is_secret": bool(row["is_secret"])}
    return result


def get(key: str, default: str = "") -> str:
    row = query_one("SELECT value FROM settings WHERE key = ?", (key,))
    return row["value"] if row else default


def set_many(values: dict[str, str], secret_keys: set[str] | None = None) -> None:
    secret_keys = secret_keys or set()
    now = utc_now_iso()
    for key, value in values.items():
        existing = query_one("SELECT key, is_secret FROM settings WHERE key = ?", (key,))
        is_secret = 1 if key in secret_keys else (int(existing["is_secret"]) if existing else 0)
        execute(
            "INSERT INTO settings (key, value, is_secret, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
            "is_secret = excluded.is_secret, updated_at = excluded.updated_at",
            (key, str(value), is_secret, now),
        )


# ---------- 乐器状态 ----------

def list_instrument_states() -> dict[str, dict[str, Any]]:
    rows = query_all("SELECT * FROM instrument_states")
    return {row["instrument_id"]: row for row in rows}


def ensure_instrument(instrument_id: str, sort_order: int) -> None:
    existing = query_one(
        "SELECT instrument_id FROM instrument_states WHERE instrument_id = ?", (instrument_id,)
    )
    if existing is None:
        execute(
            "INSERT INTO instrument_states (instrument_id, enabled, sort_order, updated_at) "
            "VALUES (?, 1, ?, ?)",
            (instrument_id, sort_order, utc_now_iso()),
        )


def set_instrument_state(instrument_id: str, enabled: bool | None, sort_order: int | None) -> None:
    current = query_one(
        "SELECT * FROM instrument_states WHERE instrument_id = ?", (instrument_id,)
    )
    if current is None:
        execute(
            "INSERT INTO instrument_states (instrument_id, enabled, sort_order, updated_at) "
            "VALUES (?, ?, ?, ?)",
            (
                instrument_id,
                1 if enabled is None else int(enabled),
                0 if sort_order is None else sort_order,
                utc_now_iso(),
            ),
        )
        return
    execute(
        "UPDATE instrument_states SET enabled = ?, sort_order = ?, updated_at = ? "
        "WHERE instrument_id = ?",
        (
            1 if enabled is None else int(enabled),
            current["sort_order"] if sort_order is None else sort_order,
            utc_now_iso(),
            instrument_id,
        ),
    )


def list_instruments_admin() -> list[dict[str, Any]]:
    return query_all("SELECT * FROM instrument_states ORDER BY sort_order ASC, instrument_id ASC")
