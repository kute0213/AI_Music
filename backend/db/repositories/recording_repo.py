"""录音仓储。"""

from __future__ import annotations

from typing import Any

from backend.db.connection import execute, query_all, query_one, scalar
from backend.utils.timeutil import utc_now_iso


def create(
    rec_id: str,
    user_id: int,
    title: str,
    original_name: str,
    file_name: str,
    mime: str,
    size_bytes: int,
    duration_sec: float,
) -> None:
    execute(
        "INSERT INTO recordings (id, user_id, title, original_name, file_name, mime, "
        "size_bytes, duration_sec, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (rec_id, user_id, title, original_name, file_name, mime, size_bytes, duration_sec, utc_now_iso()),
    )


def get(rec_id: str) -> dict[str, Any] | None:
    return query_one("SELECT * FROM recordings WHERE id = ?", (rec_id,))


def list_by_user(user_id: int, page: int = 1, size: int = 20) -> tuple[list[dict[str, Any]], int]:
    total = int(scalar("SELECT COUNT(*) FROM recordings WHERE user_id = ?", (user_id,)))
    rows = query_all(
        "SELECT * FROM recordings WHERE user_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
        (user_id, size, (page - 1) * size),
    )
    return rows, total


def rename(rec_id: str, title: str) -> None:
    execute("UPDATE recordings SET title = ? WHERE id = ?", (title, rec_id))


def delete(rec_id: str) -> None:
    execute("DELETE FROM recordings WHERE id = ?", (rec_id,))
