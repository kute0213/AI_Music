"""v1 接口汇总。"""

from __future__ import annotations

from flask import Blueprint

from backend.api.v1.ai_routes import ai_bp
from backend.api.v1.instrument_routes import instruments_bp
from backend.api.v1.project_routes import projects_bp
from backend.api.v1.recording_routes import recordings_bp
from backend.api.v1.render_routes import renders_bp
from backend.api.v1.settings_routes import settings_bp
from backend.api.v1.system_routes import system_bp

api_bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")

for _bp in (
    instruments_bp,
    projects_bp,
    renders_bp,
    recordings_bp,
    ai_bp,
    settings_bp,
    system_bp,
):
    api_bp.register_blueprint(_bp)
