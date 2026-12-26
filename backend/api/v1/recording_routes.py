"""录音接口 /api/v1/recordings。"""

from __future__ import annotations

from flask import Blueprint, request, send_file

from backend.core.request_context import get_current_user
from backend.core.errors import ApiError
from backend.core.response import created, ok, paginated
from backend.core.security import require_auth
from backend.core.validators import get_str, json_body, pagination
from backend.services import recording_service

recordings_bp = Blueprint("recordings", __name__, url_prefix="/recordings")


@recordings_bp.post("")
@require_auth
def upload():
    file_storage = request.files.get("file")
    title = (request.form.get("title") or "").strip()[:80]
    try:
        duration = float(request.form.get("duration_sec") or 0)
    except ValueError:
        duration = 0.0
    result = recording_service.upload(get_current_user(), file_storage, title, duration)
    return created(result)


@recordings_bp.get("")
@require_auth
def list_recordings():
    page, size = pagination()
    data = recording_service.list_recordings(get_current_user(), page, size)
    return paginated(data["items"], data["page"], data["size"], data["total"])


@recordings_bp.get("/<rec_id>")
@require_auth
def detail(rec_id: str):
    return ok({"recording": recording_service.detail(get_current_user(), rec_id)})


@recordings_bp.get("/<rec_id>/stream")
@require_auth
def stream(rec_id: str):
    path, mime, title = recording_service.stream_path(get_current_user(), rec_id)
    as_attachment = request.args.get("download") in {"1", "true"}
    return send_file(
        path,
        mimetype=mime,
        as_attachment=as_attachment,
        download_name=title if as_attachment else None,
        conditional=True,
    )


@recordings_bp.patch("/<rec_id>")
@require_auth
def rename(rec_id: str):
    data = json_body()
    title = get_str(data, "title", max_len=80)
    return ok({"recording": recording_service.rename(get_current_user(), rec_id, title)})


@recordings_bp.delete("/<rec_id>")
@require_auth
def delete(rec_id: str):
    recording_service.delete(get_current_user(), rec_id)
    return ok({"deleted": True})
