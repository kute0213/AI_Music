"""接口层装配。"""

from __future__ import annotations

from flask import Flask

from backend.api.v1 import api_bp
from backend.api.v1.file_routes import files_bp


def register_blueprints(app: Flask) -> None:
    app.register_blueprint(api_bp)
    app.register_blueprint(files_bp)
