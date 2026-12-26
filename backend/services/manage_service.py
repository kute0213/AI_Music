"""本地偏好设置与任务维护。"""

from __future__ import annotations

import time
from typing import Any

from backend.ai import provider
from backend.audio import encoder
from backend.config.settings import APP_VERSION, settings
from backend.core.errors import ApiError
from backend.db.repositories import render_repo, setting_repo
from backend.services import instrument_service, settings_service
from backend.utils.files import dir_size, remove_quietly, safe_path


def info() -> dict[str, Any]:
    """软件信息：版本、存储占用、AI 状态。"""
    config = settings_service.ai_config()
    return {
        "version": APP_VERSION,
        "storage": {
            "renders_bytes": dir_size(settings.renders_dir),
            "recordings_bytes": dir_size(settings.recordings_dir),
            "db_bytes": settings.db_path.stat().st_size if settings.db_path.exists() else 0,
        },
        "ai": {"provider": config.provider, "available": config.available},
        "ffmpeg": {
            "available": encoder.ffmpeg_available(),
            "version": encoder.ffmpeg_version(),
        },
    }


def get_settings() -> dict[str, Any]:
    return settings_service.settings_payload()


def update_settings(payload: dict[str, Any]) -> dict[str, Any]:
    updated = settings_service.update(payload)
    return {"updated": updated, "settings": get_settings()}


def test_ai(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """连通性测试，允许用表单里的临时值覆盖已保存配置。"""
    config = settings_service.ai_config()
    data = payload or {}
    chosen = str(data.get("ai_provider") or "").strip().lower()
    if chosen and chosen != "none":
        config.provider = chosen
        config.base_url = (
            str(data.get("ai_base_url") or "").strip()
            or provider.DEFAULT_BASE_URLS.get(chosen, "")
        )
    model = str(data.get("ai_model") or "").strip()
    if model:
        config.model = model
    key = str(data.get("ai_api_key") or "").strip()
    if key and not key.startswith("****"):
        config.api_key = key
    try:
        timeout = int(data.get("ai_timeout_sec") or 0)
    except (TypeError, ValueError):
        timeout = 0
    if timeout > 0:
        config.timeout = max(10, min(180, timeout))

    if not config.available:
        raise ApiError(40003, "请先填写 Provider、Base URL、模型与 API Key")
    started = time.time()
    try:
        result = provider.test_connection(config)
    except provider.AIProviderError as exc:
        raise ApiError(50201, f"连通性测试失败：{exc}") from exc
    return {
        "ok": True,
        "latency_ms": int((time.time() - started) * 1000),
        "message": str(result.get("latency_hint", ""))[:120],
    }


def list_instruments() -> list[dict[str, Any]]:
    states = setting_repo.list_instrument_states()
    items = instrument_service.list_all()
    for item in items:
        state = states.get(item["id"], {})
        item["sort_order"] = int(state.get("sort_order", item.get("sort_order", 0)))
    return items


def update_instrument(instrument_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    item = instrument_service.detail(instrument_id)
    enabled = payload.get("enabled")
    sort_order = payload.get("sort_order")
    if enabled is None and sort_order is None:
        raise ApiError(40003, "没有需要更新的字段")
    if sort_order is not None:
        try:
            sort_order = int(sort_order)
        except (TypeError, ValueError) as exc:
            raise ApiError(40003, "sort_order 必须是整数") from exc
    setting_repo.set_instrument_state(
        instrument_id,
        None if enabled is None else bool(enabled),
        sort_order,
    )
    return {"instrument": item, "enabled": bool(enabled) if enabled is not None else item["enabled"]}


def list_renders(status: str, page: int, size: int) -> dict[str, Any]:
    rows, total = render_repo.list_jobs(status=status or None, page=page, size=size)
    items = []
    for row in rows:
        items.append(
            {
                "id": row["id"],
                "project_id": row["project_id"],
                "project_title": row.get("project_title"),
                "kind": row["kind"],
                "status": row["status"],
                "progress": row["progress"],
                "format": row["format"],
                "error": row["error"],
                "file_size": row["file_size"],
                "duration_sec": row["duration_sec"],
                "created_at": row["created_at"],
                "finished_at": row["finished_at"],
            }
        )
    return {
        "items": items,
        "page": page,
        "size": size,
        "total": total,
        "pages": (total + size - 1) // size,
    }


def retry_render(job_id: str) -> dict[str, Any]:
    row = render_repo.get(job_id)
    if not row:
        raise ApiError(40401, "任务不存在")
    if row["status"] == "running":
        raise ApiError(40003, "任务正在执行中")
    render_repo.requeue(job_id)
    from backend.jobs import queue

    queue.notify()
    return {"job_id": job_id, "status": "pending"}


def delete_render(job_id: str) -> None:
    row = render_repo.get(job_id)
    if not row:
        raise ApiError(40401, "任务不存在")
    if row.get("file_name"):
        remove_quietly(safe_path("renders", row["file_name"]))
    render_repo.delete(job_id)


def cleanup(scope: str) -> dict[str, Any]:
    if scope not in {"previews", "orphans", "tmp", "all"}:
        raise ApiError(40003, "scope 仅支持 previews/orphans/tmp/all", details={"field": "scope"})
    removed = 0
    if scope in {"previews", "all"}:
        rows, _total = render_repo.list_jobs(kind="preview", page=1, size=500)
        for row in rows:
            if row.get("file_name"):
                remove_quietly(safe_path("renders", row["file_name"]))
            render_repo.delete(row["id"])
            removed += 1
    if scope in {"orphans", "all"}:
        from backend.db.connection import query_all

        known = {row["file_name"] for row in query_all("SELECT file_name FROM renders WHERE file_name IS NOT NULL")}
        for path in settings.renders_dir.iterdir():
            if path.is_file() and path.name not in known:
                remove_quietly(path)
                removed += 1
    if scope in {"tmp", "all"}:
        for path in settings.tmp_dir.iterdir():
            if path.is_file():
                remove_quietly(path)
                removed += 1
    return {"scope": scope, "removed": removed}
