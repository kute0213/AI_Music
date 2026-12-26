"""本地用户仓储：自部署版本仅保留归属主体所需的最小操作。"""

from __future__ import annotations

from typing import Any

from backend.db.connection import execute, query_one
from backend.utils.timeutil import utc_now_iso


def get_by_id(user_id: int) -> dict[str, Any] | None:
    return query_one("SELECT * FROM users WHERE id = ?", (user_id,))


def get_by_username(username: str) -> dict[str, Any] | None:
    return query_one("SELECT * FROM users WHERE username = ?", (username,))


def create(username: str, display_name: str, email: str | None = None) -> int:
    now = utc_now_iso()
    return execute(
        """
        INSERT INTO users (username, email, display_name, role, status, created_at, updated_at)
        VALUES (?, ?, ?, 'admin', 'active', ?, ?)
        """,
        (username, email, display_name, now, now),
    )
