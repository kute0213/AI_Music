"""本地设置接口 /api/v1/settings（软件偏好与维护）。"""

from __future__ import annotations

from flask import Blueprint, request

from backend.audio import soundfont_store
from backend.core.errors import ApiError
from backend.core.response import ok, paginated
from backend.core.security import require_auth
from backend.core.validators import get_str, json_body, pagination
from backend.services import manage_service

settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


@settings_bp.get("/info")
@require_auth
def info():
    return ok(manage_service.info())


@settings_bp.get("")
@require_auth
def get_settings():
    return ok({"settings": manage_service.get_settings()})


@settings_bp.put("")
@require_auth
def update_settings():
    return ok(manage_service.update_settings(json_body()))


@settings_bp.post("/test-ai")
@require_auth
def test_ai():
    return ok(manage_service.test_ai(json_body()))


@settings_bp.get("/instruments")
@require_auth
def list_instruments():
    return ok({"items": manage_service.list_instruments()})


@settings_bp.patch("/instruments/<instrument_id>")
@require_auth
def update_instrument(instrument_id: str):
    return ok(manage_service.update_instrument(instrument_id, json_body()))


@settings_bp.get("/renders")
@require_auth
def list_renders():
    page, size = pagination()
    data = manage_service.list_renders((request.args.get("status") or "").strip(), page, size)
    return paginated(data["items"], data["page"], data["size"], data["total"])


@settings_bp.post("/renders/<job_id>/retry")
@require_auth
def retry_render(job_id: str):
    return ok(manage_service.retry_render(job_id))


@settings_bp.delete("/renders/<job_id>")
@require_auth
def delete_render(job_id: str):
    manage_service.delete_render(job_id)
    return ok({"deleted": True})


@settings_bp.post("/maintenance/cleanup")
@require_auth
def cleanup():
    data = json_body()
    scope = get_str(data, "scope", required=False, default="all")
    return ok(manage_service.cleanup(scope))


@settings_bp.get("/soundfont")
@require_auth
def soundfont_status():
    return ok(soundfont_store.status())


@settings_bp.post("/soundfont/download")
@require_auth
def soundfont_download():
    url = get_str(json_body(), "url", required=False, default="")
    return ok(soundfont_store.download_async(url))


@settings_bp.post("/soundfont/upload")
@require_auth
def soundfont_upload():
    file = request.files.get("file")
    if file is None or not file.filename:
        raise ApiError(40003, "请选择 .sf2 文件")
    try:
        soundfont_store.save_upload(file.filename, file)
    except ValueError as exc:
        raise ApiError(40003, str(exc)) from exc
    return ok(soundfont_store.status())


@settings_bp.delete("/soundfont")
@require_auth
def soundfont_delete():
    return ok({"removed": soundfont_store.remove()})
