"""渲染接口 /api/v1/renders。"""

from __future__ import annotations

from datetime import datetime

from flask import Blueprint, request, send_file

from backend.core.request_context import get_current_user
from backend.core.errors import ApiError
from backend.core.response import ok, paginated
from backend.core.security import require_auth
from backend.core.validators import get_bool, get_int, json_body, pagination
from backend.services import render_service

renders_bp = Blueprint("renders", __name__, url_prefix="/renders")


@renders_bp.post("")
@require_auth
def create_render():
    data = json_body()
    project_id = get_int(data, "project_id", required=True, min_value=1)
    fmt = (data.get("format") or "mp3").lower()
    sample_rate = get_int(data, "sample_rate", default=44100, min_value=8000, max_value=96000)
    include_metronome = get_bool(data, "include_metronome", False)
    job = render_service.create_export(
        get_current_user(), int(project_id), fmt, int(sample_rate), include_metronome
    )
    return ok(job, status=202)


@renders_bp.post("/preview")
@require_auth
def create_preview():
    data = json_body()
    score = data.get("score")
    if not isinstance(score, dict):
        raise ApiError(40004, "缺少乐谱内容", details={"field": "score"})
    max_seconds = float(data.get("max_seconds") or 60)
    sample_rate = get_int(data, "sample_rate", default=44100, min_value=8000, max_value=96000)
    job = render_service.create_preview(get_current_user(), score, max_seconds, int(sample_rate))
    return ok(job, status=202)


@renders_bp.get("")
@require_auth
def list_renders():
    page, size = pagination()
    project_id = request.args.get("project_id")
    job = render_service.list_jobs(
        get_current_user(),
        project_id=int(project_id) if project_id else None,
        kind=request.args.get("kind") or None,
        status=request.args.get("status") or None,
        page=page,
        size=size,
    )
    return paginated(job["items"], job["page"], job["size"], job["total"])


@renders_bp.get("/<job_id>")
@require_auth
def get_render(job_id: str):
    return ok(render_service.get_job(get_current_user(), job_id))


@renders_bp.get("/<job_id>/download")
@require_auth
def download(job_id: str):
    path, title = render_service.download_info(get_current_user(), job_id)
    extension = path.suffix.lstrip(".")
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    clean_title = "".join(ch for ch in title if ch.isalnum() or ch in "-_ ").strip() or "monostudio"
    return send_file(
        path,
        as_attachment=True,
        download_name=f"{clean_title}_{stamp}.{extension}",
        mimetype="audio/mpeg" if extension == "mp3" else "audio/wav",
    )


@renders_bp.delete("/<job_id>")
@require_auth
def delete_render(job_id: str):
    render_service.delete_job(get_current_user(), job_id)
    return ok({"deleted": True})
