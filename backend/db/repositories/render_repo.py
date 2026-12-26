"""渲染任务仓储。"""

from __future__ import annotations

from typing import Any

from backend.db.connection import execute, execute_rowcount, query_all, query_one, scalar
from backend.utils.timeutil import utc_now_iso


def create(
    job_id: str,
    user_id: int,
    project_id: int | None,
    kind: str,
    fmt: str,
    sample_rate: int,
    score_json: str,
) -> None:
    execute(
        "INSERT INTO renders (id, user_id, project_id, kind, status, progress, format, "
        "sample_rate, score_json, created_at) VALUES (?, ?, ?, ?, 'pending', 0, ?, ?, ?, ?)",
        (job_id, user_id, project_id, kind, fmt, sample_rate, score_json, utc_now_iso()),
    )


def get(job_id: str) -> dict[str, Any] | None:
    return query_one("SELECT * FROM renders WHERE id = ?", (job_id,))


def next_pending() -> dict[str, Any] | None:
    return query_one(
        "SELECT * FROM renders WHERE status = 'pending' ORDER BY created_at ASC LIMIT 1"
    )


def mark_running(job_id: str) -> None:
    execute(
        "UPDATE renders SET status = 'running', started_at = ?, attempts = attempts + 1 WHERE id = ?",
        (utc_now_iso(), job_id),
    )


def set_progress(job_id: str, progress: int) -> None:
    execute(
        "UPDATE renders SET progress = ? WHERE id = ? AND status = 'running'",
        (max(0, min(100, int(progress))), job_id),
    )


def mark_done(job_id: str, file_name: str, file_size: int, duration_sec: float) -> None:
    execute(
        "UPDATE renders SET status = 'done', progress = 100, file_name = ?, file_size = ?, "
        "duration_sec = ?, error = NULL, finished_at = ? WHERE id = ?",
        (file_name, file_size, duration_sec, utc_now_iso(), job_id),
    )


def mark_failed(job_id: str, error: str) -> None:
    execute(
        "UPDATE renders SET status = 'failed', error = ?, finished_at = ? WHERE id = ?",
        (error[:500], utc_now_iso(), job_id),
    )


def requeue(job_id: str) -> None:
    execute(
        "UPDATE renders SET status = 'pending', progress = 0, error = NULL, attempts = 0, "
        "started_at = NULL, finished_at = NULL WHERE id = ?",
        (job_id,),
    )


def reset_stale() -> int:
    """进程重启后把 running 重置为 pending。"""
    return execute_rowcount(
        "UPDATE renders SET status = 'pending', progress = 0 WHERE status = 'running'"
    )


def delete(job_id: str) -> None:
    execute("DELETE FROM renders WHERE id = ?", (job_id,))


def list_jobs(
    *,
    user_id: int | None = None,
    project_id: int | None = None,
    kind: str | None = None,
    status: str | None = None,
    page: int = 1,
    size: int = 20,
) -> tuple[list[dict[str, Any]], int]:
    where = ["1=1"]
    params: list[Any] = []
    if user_id is not None:
        where.append("r.user_id = ?")
        params.append(user_id)
    if project_id is not None:
        where.append("r.project_id = ?")
        params.append(project_id)
    if kind:
        where.append("r.kind = ?")
        params.append(kind)
    if status:
        where.append("r.status = ?")
        params.append(status)
    clause = " AND ".join(where)
    total = int(scalar(f"SELECT COUNT(*) FROM renders r WHERE {clause}", tuple(params)))
    rows = query_all(
        f"SELECT r.id, r.user_id, r.project_id, r.kind, r.status, r.progress, r.format, "
        f"r.sample_rate, r.duration_sec, r.file_name, r.file_size, r.error, r.attempts, "
        f"r.created_at, r.started_at, r.finished_at, p.title AS project_title "
        f"FROM renders r LEFT JOIN projects p ON p.id = r.project_id "
        f"WHERE {clause} ORDER BY r.created_at DESC LIMIT ? OFFSET ?",
        (*params, size, (page - 1) * size),
    )
    return rows, total


def count_active_by_user(user_id: int) -> int:
    return int(
        scalar(
            "SELECT COUNT(*) FROM renders WHERE user_id = ? AND status IN ('pending','running')",
            (user_id,),
        )
    )
