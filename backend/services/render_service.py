"""渲染服务：任务创建、进度、下载与清理。"""

from __future__ import annotations

import json
import logging
import math
import uuid
from typing import Any

from backend.audio.score import MAX_DURATION_SECONDS, Score, ScoreValidationError
from backend.config.settings import settings
from backend.core.errors import ApiError
from backend.db.repositories import project_repo, render_repo
from backend.jobs import queue
from backend.services import instrument_service, settings_service
from backend.utils.files import remove_quietly, safe_path

logger = logging.getLogger(__name__)

MAX_ACTIVE_PER_USER = 2
ALLOWED_FORMATS = {"wav", "mp3"}
ALLOWED_SAMPLE_RATES = {44100, 48000}


def _payload(row: dict[str, Any]) -> dict[str, Any]:
    file_name = row.get("file_name")
    return {
        "job_id": row["id"],
        "id": row["id"],
        "project_id": row.get("project_id"),
        "project_title": row.get("project_title"),
        "kind": row["kind"],
        "status": row["status"],
        "progress": int(row.get("progress") or 0),
        "format": row["format"],
        "sample_rate": row["sample_rate"],
        "duration_sec": round(float(row.get("duration_sec") or 0), 2),
        "file_size": int(row.get("file_size") or 0),
        "error": row.get("error"),
        "created_at": row.get("created_at"),
        "finished_at": row.get("finished_at"),
        "url": f"/files/renders/{file_name}" if row["status"] == "done" and file_name else None,
    }


def _create_job(
    *,
    user_id: int,
    project_id: int | None,
    kind: str,
    fmt: str,
    sample_rate: int,
    score: Score,
) -> dict[str, Any]:
    if render_repo.count_active_by_user(user_id) >= MAX_ACTIVE_PER_USER:
        raise ApiError(42902, "渲染任务过多，请等待当前任务完成")
    job_id = uuid.uuid4().hex
    payload = score.to_dict()
    render_repo.create(
        job_id=job_id,
        user_id=user_id,
        project_id=project_id,
        kind=kind,
        fmt=fmt,
        sample_rate=sample_rate,
        score_json=json.dumps(payload, ensure_ascii=False),
    )
    queue.notify()
    logger.info("创建渲染任务 %s (kind=%s)", job_id, kind)
    return _payload(render_repo.get(job_id))


def _validate_options(fmt: str, sample_rate: int) -> None:
    if fmt not in ALLOWED_FORMATS:
        raise ApiError(40003, "仅支持 wav / mp3", details={"field": "format"})
    if int(sample_rate) not in ALLOWED_SAMPLE_RATES:
        raise ApiError(40003, "采样率仅支持 44100 / 48000", details={"field": "sample_rate"})


def create_export(
    user: dict[str, Any],
    project_id: int,
    fmt: str = "mp3",
    sample_rate: int = 44100,
    include_metronome: bool = False,
) -> dict[str, Any]:
    _validate_options(fmt, sample_rate)
    row = project_repo.get(int(project_id))
    if not row:
        raise ApiError(40401, "乐曲不存在")
    if row["user_id"] != user["id"] and user["role"] != "admin":
        raise ApiError(40301, "无权导出该乐曲")

    try:
        score = Score.from_dict(json.loads(row["score_json"]))
    except (json.JSONDecodeError, ScoreValidationError) as exc:
        raise ApiError(40004, "乐曲数据损坏，无法渲染") from exc

    for instrument_id in score.instrument_ids():
        instrument_service.require_enabled(instrument_id)
    limit = settings_service.max_render_seconds()
    if score.duration_seconds() > limit:
        raise ApiError(42201, f"乐曲超过 {limit} 秒上限，请缩短后再导出")

    score.settings["metronome"] = bool(include_metronome)
    return _create_job(
        user_id=user["id"],
        project_id=row["id"],
        kind="export",
        fmt=fmt,
        sample_rate=int(sample_rate),
        score=score,
    )


def create_preview(
    user: dict[str, Any],
    score_payload: dict[str, Any],
    max_seconds: float = 60.0,
    sample_rate: int = 44100,
) -> dict[str, Any]:
    _validate_options("wav", sample_rate)
    try:
        score = Score.from_dict(score_payload)
    except ScoreValidationError as exc:
        raise ApiError(40004, "乐谱结构非法", details={"errors": exc.errors[:6]}) from exc

    for instrument_id in score.instrument_ids():
        instrument_service.require_enabled(instrument_id)

    max_seconds = float(max(5.0, min(60.0, max_seconds)))
    tempo = max(1, score.tempo)
    limit_beats = max_seconds * tempo / 60.0
    if score.last_beat() > limit_beats:
        for track in score.tracks:
            track["notes"] = [
                note for note in track["notes"] if note["start"] < limit_beats
            ]
        score.settings["bars"] = max(1, int(math.ceil(limit_beats / score.beats_per_bar)))

    return _create_job(
        user_id=user["id"],
        project_id=None,
        kind="preview",
        fmt="wav",
        sample_rate=int(sample_rate),
        score=score,
    )


def _owned_job(user: dict[str, Any], job_id: str) -> dict[str, Any]:
    row = render_repo.get(job_id)
    if not row:
        raise ApiError(40401, "渲染任务不存在")
    if row["user_id"] != user["id"] and user["role"] != "admin":
        raise ApiError(40301, "无权访问该渲染任务")
    return row


def get_job(user: dict[str, Any], job_id: str) -> dict[str, Any]:
    _owned_job(user, job_id)
    return _payload(_owned_row_with_title(job_id))


def _owned_row_with_title(job_id: str) -> dict[str, Any]:
    direct = render_repo.get(job_id)
    if not direct:
        raise ApiError(40401, "渲染任务不存在")
    title = None
    if direct.get("project_id"):
        project = project_repo.get(direct["project_id"])
        title = project["title"] if project else None
    direct["project_title"] = title
    return direct


def list_jobs(
    user: dict[str, Any],
    *,
    project_id: int | None = None,
    kind: str | None = None,
    status: str | None = None,
    page: int = 1,
    size: int = 20,
) -> dict[str, Any]:
    rows, total = render_repo.list_jobs(
        user_id=user["id"] if user["role"] != "admin" else None,
        project_id=project_id,
        kind=kind,
        status=status,
        page=page,
        size=size,
    )
    items = [_payload(row) for row in rows]
    return {
        "items": items,
        "page": page,
        "size": size,
        "total": total,
        "pages": (total + size - 1) // size,
    }


def delete_job(user: dict[str, Any], job_id: str) -> None:
    row = _owned_job(user, job_id)
    if row.get("file_name"):
        remove_quietly(safe_path("renders", row["file_name"]))
    render_repo.delete(job_id)


def download_info(user: dict[str, Any], job_id: str) -> tuple[Any, str]:
    row = _owned_job(user, job_id)
    if row["status"] != "done" or not row.get("file_name"):
        raise ApiError(40901, "文件尚未生成完成")
    path = safe_path("renders", row["file_name"])
    if path is None or not path.exists():
        raise ApiError(40401, "文件已被清理，请重新渲染")

    title = "monostudio"
    if row.get("project_id"):
        project = project_repo.get(row["project_id"])
        if project:
            title = project["title"]
    return path, title


def resolve_render_path(file_name: str):
    """供 /files/renders 使用：只允许已完成任务的 UUID 文件名。"""
    from backend.db.connection import query_one

    path = safe_path("renders", file_name)
    if path is None:
        return None
    row = query_one("SELECT status FROM renders WHERE id = ?", (file_name.split(".")[0],))
    if not row or row["status"] != "done":
        return None
    return path if path.exists() else None
