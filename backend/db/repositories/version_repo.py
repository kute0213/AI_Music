"""曲目版本快照仓储。"""

from __future__ import annotations

from typing import Any

from backend.db.connection import execute, query_all, query_one, scalar
from backend.utils.timeutil import utc_now_iso

MAX_VERSIONS = 20


def add(project_id: int, version: int, title: str, score_json: str, note: str = "") -> None:
    execute(
        "INSERT OR REPLACE INTO project_versions (project_id, version, title, score_json, note, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (project_id, version, title, score_json, note, utc_now_iso()),
    )


def get(project_id: int, version: int) -> dict[str, Any] | None:
    return query_one(
        "SELECT * FROM project_versions WHERE project_id = ? AND version = ?",
        (project_id, version),
    )


def list_versions(project_id: int, page: int = 1, size: int = 20) -> tuple[list[dict[str, Any]], int]:
    total = int(scalar("SELECT COUNT(*) FROM project_versions WHERE project_id = ?", (project_id,)))
    rows = query_all(
        "SELECT id, project_id, version, title, note, created_at FROM project_versions "
        "WHERE project_id = ? ORDER BY version DESC LIMIT ? OFFSET ?",
        (project_id, size, (page - 1) * size),
    )
    return rows, total


def prune(project_id: int, keep: int = MAX_VERSIONS) -> None:
    execute(
        "DELETE FROM project_versions WHERE project_id = ? AND version NOT IN ("
        "  SELECT version FROM project_versions WHERE project_id = ? ORDER BY version DESC LIMIT ?"
        ")",
        (project_id, project_id, keep),
    )
