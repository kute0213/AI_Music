"""曲目（工程）仓储。"""

from __future__ import annotations

import json
from typing import Any

from backend.db.connection import execute, execute_rowcount, query_all, query_one, scalar
from backend.utils.timeutil import utc_now_iso

_LIST_FIELDS = (
    "id, user_id, title, description, tempo, bars, track_count, duration_sec, "
    "instrument_ids, is_template, version, created_at, updated_at"
)


def create(
    user_id: int,
    title: str,
    score_json: str,
    tempo: int,
    bars: int,
    track_count: int,
    duration_sec: float,
    instrument_ids: list[str],
    is_template: int = 0,
    description: str = "",
) -> int:
    now = utc_now_iso()
    return execute(
        """
        INSERT INTO projects (user_id, title, description, score_json, tempo, bars,
                              track_count, duration_sec, instrument_ids, is_template,
                              version, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (
            user_id,
            title,
            description,
            score_json,
            tempo,
            bars,
            track_count,
            duration_sec,
            json.dumps(instrument_ids, ensure_ascii=False),
            is_template,
            now,
            now,
        ),
    )


def get(project_id: int) -> dict[str, Any] | None:
    return query_one("SELECT * FROM projects WHERE id = ?", (project_id,))


def touch(project_id: int, score_json: str, tempo: int, bars: int, track_count: int,
          duration_sec: float, instrument_ids: list[str]) -> None:
    execute(
        "UPDATE projects SET score_json = ?, tempo = ?, bars = ?, track_count = ?, "
        "duration_sec = ?, instrument_ids = ?, updated_at = ? WHERE id = ?",
        (
            score_json,
            tempo,
            bars,
            track_count,
            duration_sec,
            json.dumps(instrument_ids, ensure_ascii=False),
            utc_now_iso(),
            project_id,
        ),
    )


def save(
    project_id: int,
    user_id: int,
    expected_version: int,
    title: str,
    score_json: str,
    tempo: int,
    bars: int,
    track_count: int,
    duration_sec: float,
    instrument_ids: list[str],
) -> int:
    """乐观锁保存，返回新版本号；冲突返回 0。"""
    new_version = expected_version + 1
    changed = execute_rowcount(
        """
        UPDATE projects
           SET title = ?, score_json = ?, tempo = ?, bars = ?, track_count = ?,
               duration_sec = ?, instrument_ids = ?, version = ?, updated_at = ?
         WHERE id = ? AND user_id = ? AND version = ?
        """,
        (
            title,
            score_json,
            tempo,
            bars,
            track_count,
            duration_sec,
            json.dumps(instrument_ids, ensure_ascii=False),
            new_version,
            utc_now_iso(),
            project_id,
            user_id,
            expected_version,
        ),
    )
    return new_version if changed else 0


def replace_content(
    project_id: int,
    title: str,
    score_json: str,
    tempo: int,
    bars: int,
    track_count: int,
    duration_sec: float,
    instrument_ids: list[str],
) -> int:
    """回滚等场景：直接替换内容并升版本，返回新版本号。"""
    row = get(project_id)
    new_version = int(row["version"]) + 1 if row else 1
    execute(
        "UPDATE projects SET title = ?, score_json = ?, tempo = ?, bars = ?, track_count = ?, "
        "duration_sec = ?, instrument_ids = ?, version = ?, updated_at = ? WHERE id = ?",
        (
            title,
            score_json,
            tempo,
            bars,
            track_count,
            duration_sec,
            json.dumps(instrument_ids, ensure_ascii=False),
            new_version,
            utc_now_iso(),
            project_id,
        ),
    )
    return new_version


def delete(project_id: int) -> None:
    execute("DELETE FROM projects WHERE id = ?", (project_id,))


def list_by_user(
    user_id: int, q: str = "", page: int = 1, size: int = 20
) -> tuple[list[dict[str, Any]], int]:
    where = ["user_id = ?", "is_template = 0"]
    params: list[Any] = [user_id]
    if q:
        where.append("title LIKE ?")
        params.append(f"%{q}%")
    clause = " AND ".join(where)
    total = int(scalar(f"SELECT COUNT(*) FROM projects WHERE {clause}", tuple(params)))
    rows = query_all(
        f"SELECT {_LIST_FIELDS} FROM projects WHERE {clause} "
        f"ORDER BY updated_at DESC LIMIT ? OFFSET ?",
        (*params, size, (page - 1) * size),
    )
    return rows, total


def list_templates() -> list[dict[str, Any]]:
    return query_all(
        f"SELECT {_LIST_FIELDS} FROM projects WHERE is_template = 1 ORDER BY id ASC"
    )


def count_by_user(user_id: int) -> int:
    return int(scalar("SELECT COUNT(*) FROM projects WHERE user_id = ? AND is_template = 0", (user_id,)))


def vector_of_instruments(row: dict[str, Any]) -> list[str]:
    try:
        value = json.loads(row.get("instrument_ids") or "[]")
        return value if isinstance(value, list) else []
    except json.JSONDecodeError:
        return []
