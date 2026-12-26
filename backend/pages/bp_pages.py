"""页面路由：只负责渲染模板与注入 boot 配置。"""

from __future__ import annotations

from flask import Blueprint, render_template

from backend.config.settings import APP_NAME, APP_VERSION
from backend.services import settings_service

pages_bp = Blueprint("pages", __name__)


def _boot(page: str) -> dict:
    public = settings_service.public_config()
    return {
        "page": page,
        "app_name": APP_NAME,
        "version": APP_VERSION,
        "api_base": "/api/v1",
        "max_upload_mb": public["max_upload_mb"],
        "max_render_seconds": public["max_render_seconds"],
    }


@pages_bp.get("/")
def index():
    return render_template("index.html", boot=_boot("index"))


@pages_bp.get("/studio")
def studio():
    return render_template("studio.html", boot=_boot("studio"))


@pages_bp.get("/library")
def library():
    return render_template("library.html", boot=_boot("library"))


@pages_bp.get("/ai")
def ai():
    return render_template("ai.html", boot=_boot("ai"))


@pages_bp.get("/recordings")
def recordings():
    return render_template("recordings.html", boot=_boot("recordings"))


@pages_bp.get("/settings")
def settings_preferences():
    return render_template("settings/preferences.html", boot=_boot("settings"))


@pages_bp.get("/settings/instruments")
def settings_instruments():
    return render_template("settings/instruments.html", boot=_boot("settings-instruments"))


@pages_bp.get("/settings/renders")
def settings_renders():
    return render_template("settings/renders.html", boot=_boot("settings-renders"))
