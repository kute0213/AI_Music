"""AI 对话消息仓储。"""

from __future__ import annotations

from typing import Any

from backend.db.connection import execute, query_all
from backend.utils.timeutil import utc_now_iso


def add(user_id: int, project_id: int, role: str, content: str) -> None:
    execute(
        "INSERT INTO ai_chat_messages (user_id, project_id, role, content, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, project_id, role, content, utc_now_iso()),
    )


def list_by_project(project_id: int, limit: int = 60) -> list[dict[str, Any]]:
    rows = query_all(
        "SELECT role, content, created_at FROM ai_chat_messages "
        "WHERE project_id = ? ORDER BY id DESC LIMIT ?",
        (project_id, limit),
    )
    return list(reversed(rows))


def clear(project_id: int) -> None:
    execute("DELETE FROM ai_chat_messages WHERE project_id = ?", (project_id,))
