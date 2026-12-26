"""受控文件流 /files/renders/<file_name>。"""

from __future__ import annotations

from flask import Blueprint, abort, send_file

from backend.services import render_service

files_bp = Blueprint("files", __name__, url_prefix="/files")


@files_bp.get("/renders/<file_name>")
def render_file(file_name: str):
    path = render_service.resolve_render_path(file_name)
    if path is None:
        abort(404)
    mimetype = "audio/mpeg" if path.suffix == ".mp3" else "audio/wav"
    response = send_file(path, mimetype=mimetype, conditional=True)
    response.headers["Cache-Control"] = "private, max-age=86400"
    return response
