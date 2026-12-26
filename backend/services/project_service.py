"""项目服务：每个乐曲都是一个项目，含版本与导入导出。"""

from __future__ import annotations

import json
import logging
import struct
from pathlib import Path
from typing import Any

from backend.audio.midi_reader import midi_to_score
from backend.audio.midi_writer import build_midi
from backend.audio.score import Score, ScoreValidationError, empty_score
from backend.core.errors import ApiError
from backend.db.repositories import chat_repo, project_repo, render_repo, version_repo
from backend.services import instrument_service, settings_service
from backend.utils.files import remove_quietly, safe_path

logger = logging.getLogger(__name__)

MAX_PROJECTS = 200
MAX_IMPORT_BYTES = 2 * 1024 * 1024


def _item(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "tempo": row["tempo"],
        "bars": row["bars"],
        "track_count": row["track_count"],
        "duration_sec": round(float(row["duration_sec"] or 0), 2),
        "instrument_ids": project_repo.vector_of_instruments(row),
        "description": row.get("description") or "",
        "is_template": bool(row.get("is_template")),
        "version": row["version"],
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def list_projects(user: dict[str, Any], q: str, page: int, size: int) -> dict[str, Any]:
    rows, total = project_repo.list_by_user(user["id"], q=q, page=page, size=size)
    return {
        "items": [_item(row) for row in rows],
        "page": page,
        "size": size,
        "total": total,
        "pages": (total + size - 1) // size,
    }


def templates() -> list[dict[str, Any]]:
    return [_item(row) for row in project_repo.list_templates()]


def _create_from_score(user_id: int, title: str, score: Score, description: str = "") -> dict[str, Any]:
    project_id = project_repo.create(
        user_id=user_id,
        title=title[:80],
        score_json=json.dumps(score.to_dict(), ensure_ascii=False),
        tempo=score.tempo,
        bars=score.bars,
        track_count=len(score.tracks),
        duration_sec=score.duration_seconds(),
        instrument_ids=score.instrument_ids(),
        description=description,
    )
    return detail(user_id, project_id)


def create(
    user: dict[str, Any],
    title: str,
    template_id: int | None = None,
    tempo: int | None = None,
    bars: int | None = None,
) -> dict[str, Any]:
    if project_repo.count_by_user(user["id"]) >= MAX_PROJECTS:
        raise ApiError(40904, f"最多创建 {MAX_PROJECTS} 个项目，请先删除旧项目")

    if tempo is not None and not 30 <= int(tempo) <= 240:
        raise ApiError(40003, "速度需在 30-240 BPM 之间", details={"field": "tempo"})
    if bars is not None and not 1 <= int(bars) <= 128:
        raise ApiError(40003, "小节数需在 1-128 之间", details={"field": "bars"})

    if template_id:
        template = project_repo.get(int(template_id))
        if not template or not template["is_template"]:
            raise ApiError(40401, "模板不存在")
        score = Score.from_dict(json.loads(template["score_json"]))
        return _create_from_score(user["id"], title or template["title"], score, "来自模板")

    score = Score.from_dict(empty_score(title or "未命名项目", bars or 16, tempo or 96))
    return _create_from_score(user["id"], title or "未命名项目", score)


def create_from_score(user: dict[str, Any], title: str, score: dict[str, Any]) -> dict[str, Any]:
    """用现成乐谱直接建项目（AI 生成/对话结果落盘）。"""
    if project_repo.count_by_user(user["id"]) >= MAX_PROJECTS:
        raise ApiError(40904, f"最多创建 {MAX_PROJECTS} 个项目，请先删除旧项目")
    normalized = Score.from_dict(score)
    _check_score_instruments(normalized)
    return _create_from_score(user["id"], (title or "未命名项目")[:80], normalized, "AI 生成")


def _owned_row(user: dict[str, Any], project_id: int) -> dict[str, Any]:
    row = project_repo.get(project_id)
    if not row:
        raise ApiError(40401, "项目不存在")
    if row["user_id"] != user["id"]:
        raise ApiError(40301, "无权访问该项目")
    return row


def detail(user_id: int, project_id: int) -> dict[str, Any]:
    row = project_repo.get(project_id)
    if not row:
        raise ApiError(40401, "项目不存在")
    item = _item(row)
    item["score"] = json.loads(row["score_json"])
    item["description"] = row.get("description") or ""
    item["owner_id"] = row["user_id"]
    return {"project": item}


def get_project(user: dict[str, Any], project_id: int) -> dict[str, Any]:
    row = _owned_row(user, project_id)
    return detail(row["user_id"], project_id)


def _check_score_instruments(score: Score) -> None:
    for instrument_id in score.instrument_ids():
        instrument_service.require_enabled(instrument_id)


def replace_score(
    user: dict[str, Any],
    project_id: int,
    score: dict[str, Any],
    *,
    title: str | None = None,
    note: str = "AI 修改",
) -> dict[str, Any]:
    """AI 直接覆盖项目乐谱：忽略版本号，写入新版本。"""
    row = _owned_row(user, project_id)
    if row["is_template"]:
        raise ApiError(40301, "模板项目不可修改，请基于模板新建")
    normalized = Score.from_dict(score)
    _check_score_instruments(normalized)
    score_json = json.dumps(normalized.to_dict(), ensure_ascii=False)
    new_version = project_repo.save(
        project_id=project_id,
        user_id=row["user_id"],
        expected_version=int(row["version"]),
        title=str(title or row["title"])[:80],
        score_json=score_json,
        tempo=normalized.tempo,
        bars=normalized.bars,
        track_count=len(normalized.tracks),
        duration_sec=normalized.duration_seconds(),
        instrument_ids=normalized.instrument_ids(),
    )
    version_repo.add(project_id, new_version, str(title or row["title"]), score_json, note[:200])
    version_repo.prune(project_id)
    return detail(row["user_id"], project_id)


def save(user: dict[str, Any], project_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    row = _owned_row(user, project_id)
    if row["is_template"]:
        raise ApiError(40301, "模板项目不可修改，请基于模板新建")

    raw_score = payload.get("score")
    if not isinstance(raw_score, dict):
        raise ApiError(40004, "缺少乐谱内容", details={"field": "score"})
    try:
        score = Score.from_dict(raw_score, strict=True)
    except ScoreValidationError as exc:
        raise ApiError(40004, "乐谱结构非法", details={"errors": exc.errors[:10]}) from exc

    _check_score_instruments(score)
    if score.duration_seconds() > settings_service.max_render_seconds():
        raise ApiError(42201, f"项目超过 {settings_service.max_render_seconds()} 秒上限")

    expected = int(payload.get("version") or row["version"])
    title = str(payload.get("title") or row["title"]).strip()[:80] or row["title"]
    score_json = json.dumps(score.to_dict(), ensure_ascii=False)
    new_version = project_repo.save(
        project_id=project_id,
        user_id=row["user_id"],
        expected_version=expected,
        title=title,
        score_json=score_json,
        tempo=score.tempo,
        bars=score.bars,
        track_count=len(score.tracks),
        duration_sec=score.duration_seconds(),
        instrument_ids=score.instrument_ids(),
    )
    if not new_version:
        current = project_repo.get(project_id)
        raise ApiError(
            40902,
            "该项目已在其他窗口被修改，请刷新后重试",
            details={"current_version": current["version"] if current else expected},
        )

    version_repo.add(project_id, new_version, title, score_json, str(payload.get("note") or "")[:200])
    version_repo.prune(project_id)
    return {
        "version": new_version,
        "updated_at": project_repo.get(project_id)["updated_at"],
        "warnings": score.warnings[:8],
    }


def delete(user: dict[str, Any], project_id: int) -> None:
    row = _owned_row(user, project_id)
    if row["is_template"]:
        raise ApiError(40301, "模板项目不可删除")
    rows, _total = render_repo.list_jobs(project_id=project_id, page=1, size=100)
    for item in rows:
        if item.get("file_name"):
            path = safe_path("renders", item["file_name"])
            remove_quietly(path)
    project_repo.delete(project_id)
    chat_repo.clear(project_id)


def duplicate(user: dict[str, Any], project_id: int) -> dict[str, Any]:
    row = _owned_row(user, project_id)
    if project_repo.count_by_user(user["id"]) >= MAX_PROJECTS:
        raise ApiError(40904, f"最多创建 {MAX_PROJECTS} 个项目")
    score = Score.from_dict(json.loads(row["score_json"]))
    return _create_from_score(user["id"], f"{row['title']} (副本)"[:80], score, "副本")


def versions(user: dict[str, Any], project_id: int, page: int, size: int) -> dict[str, Any]:
    _owned_row(user, project_id)
    rows, total = version_repo.list_versions(project_id, page=page, size=size)
    return {
        "items": rows,
        "page": page,
        "size": size,
        "total": total,
        "pages": (total + size - 1) // size,
    }


def restore(user: dict[str, Any], project_id: int, version: int) -> dict[str, Any]:
    row = _owned_row(user, project_id)
    snapshot = version_repo.get(project_id, version)
    if not snapshot:
        raise ApiError(40401, "版本不存在")
    score = Score.from_dict(json.loads(snapshot["score_json"]))
    _check_score_instruments(score)

    score_json = json.dumps(score.to_dict(), ensure_ascii=False)
    new_version = project_repo.replace_content(
        project_id=project_id,
        title=snapshot["title"],
        score_json=score_json,
        tempo=score.tempo,
        bars=score.bars,
        track_count=len(score.tracks),
        duration_sec=score.duration_seconds(),
        instrument_ids=score.instrument_ids(),
    )
    version_repo.add(project_id, new_version, snapshot["title"], score_json, f"回滚到版本 {version}")
    version_repo.prune(project_id)
    return {"version": new_version, "project": detail(row["user_id"], project_id)["project"]}


def export_midi(user: dict[str, Any], project_id: int) -> tuple[bytes, str]:
    row = _owned_row(user, project_id)
    score = Score.from_dict(json.loads(row["score_json"]))
    return build_midi(score), row["title"] or "monostudio"


def import_json(user: dict[str, Any], raw: bytes, filename: str = "") -> dict[str, Any]:
    if len(raw) > MAX_IMPORT_BYTES:
        raise ApiError(40006, "文件超过 2MB 上限")
    if raw[:4] == b"MThd" or filename.lower().endswith((".mid", ".midi")):
        return _import_midi(user, raw, filename)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ApiError(40004, "文件不是合法的 JSON 乐谱") from exc
    try:
        score = Score.from_dict(payload, strict=False)
    except ScoreValidationError as exc:
        raise ApiError(40004, "乐谱结构非法", details={"errors": exc.errors[:10]}) from exc
    _check_score_instruments(score)
    title = score.data["meta"]["title"] or "导入项目"
    return _create_from_score(user["id"], title[:80], score, "导入")


def _import_midi(user: dict[str, Any], raw: bytes, filename: str) -> dict[str, Any]:
    """把 .mid 原样转成乐谱：音符、音色、速度、拍号、鼓组都按文件还原。"""
    title = Path(filename).stem if filename else "MIDI 导入"
    try:
        payload = midi_to_score(raw, title)
    except (ValueError, struct.error) as exc:
        raise ApiError(40004, f"MIDI 解析失败：{exc}") from exc
    try:
        score = Score.from_dict(payload, strict=False)
    except ScoreValidationError as exc:
        raise ApiError(40004, "乐谱结构非法", details={"errors": exc.errors[:10]}) from exc
    _check_score_instruments(score)
    return _create_from_score(user["id"], (title or "MIDI 导入")[:80], score, "MIDI 导入")
