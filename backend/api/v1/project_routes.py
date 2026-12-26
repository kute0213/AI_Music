"""项目接口 /api/v1/projects。"""

from __future__ import annotations

import io
import json

from flask import Blueprint, request, send_file

from backend.core.request_context import get_current_user
from backend.core.response import created, ok, paginated
from backend.core.security import require_auth
from backend.core.validators import get_int, get_str, json_body, pagination
from backend.services import project_service

projects_bp = Blueprint("projects", __name__, url_prefix="/projects")


@projects_bp.get("")
@require_auth
def list_projects():
    page, size = pagination()
    q = (request.args.get("q") or "").strip()[:80]
    data = project_service.list_projects(get_current_user(), q, page, size)
    return paginated(data["items"], data["page"], data["size"], data["total"])


@projects_bp.post("")
@require_auth
def create_project():
    data = json_body()
    title = get_str(data, "title", required=False, max_len=80, default="未命名项目")
    template_id = get_int(data, "template_id", min_value=1)
    tempo = get_int(data, "tempo", min_value=30, max_value=240)
    bars = get_int(data, "bars", min_value=1, max_value=128)
    project = project_service.create(get_current_user(), title, template_id, tempo, bars)
    return created(project)


@projects_bp.get("/templates")
def templates():
    return ok({"items": project_service.templates()})


@projects_bp.post("/import")
@require_auth
def import_project():
    file_storage = request.files.get("file")
    if file_storage is None:
        from backend.core.errors import ApiError

        raise ApiError(40003, "请选择 JSON 或 MIDI 文件", details={"field": "file"})
    raw = file_storage.read(2 * 1024 * 1024 + 1)
    project = project_service.import_json(get_current_user(), raw, file_storage.filename or "")
    return created(project)


@projects_bp.get("/<int:project_id>")
@require_auth
def get_project(project_id: int):
    return ok(project_service.get_project(get_current_user(), project_id))


@projects_bp.put("/<int:project_id>")
@require_auth
def save_project(project_id: int):
    result = project_service.save(get_current_user(), project_id, json_body())
    return ok(result)


@projects_bp.delete("/<int:project_id>")
@require_auth
def delete_project(project_id: int):
    project_service.delete(get_current_user(), project_id)
    return ok({"deleted": True})


@projects_bp.post("/<int:project_id>/duplicate")
@require_auth
def duplicate_project(project_id: int):
    return created(project_service.duplicate(get_current_user(), project_id))


@projects_bp.get("/<int:project_id>/versions")
@require_auth
def versions(project_id: int):
    page, size = pagination()
    data = project_service.versions(get_current_user(), project_id, page, size)
    return paginated(data["items"], data["page"], data["size"], data["total"])


@projects_bp.post("/<int:project_id>/versions/<int:version>/restore")
@require_auth
def restore(project_id: int, version: int):
    return ok(project_service.restore(get_current_user(), project_id, version))


@projects_bp.get("/<int:project_id>/export")
@require_auth
def export(project_id: int):
    fmt = (request.args.get("format") or "json").lower()
    project = project_service.get_project(get_current_user(), project_id)["project"]
    if fmt == "midi":
        content, title = project_service.export_midi(get_current_user(), project_id)
        buffer = io.BytesIO(content)
        return send_file(
            buffer,
            mimetype="audio/midi",
            as_attachment=True,
            download_name=f"{_safe(title)}.mid",
        )
    if fmt != "json":
        from backend.core.errors import ApiError

        raise ApiError(40003, "format 仅支持 json / midi", details={"field": "format"})
    raw = json.dumps(project["score"], ensure_ascii=False, indent=2).encode("utf-8")
    return send_file(
        io.BytesIO(raw),
        mimetype="application/json",
        as_attachment=True,
        download_name=f"{_safe(project['title'])}.json",
    )


def _safe(title: str) -> str:
    keep = "".join(ch for ch in title if ch.isalnum() or ch in "-_ ").strip()
    return keep[:40] or "monostudio"
