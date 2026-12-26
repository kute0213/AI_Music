"""应用工厂：配置、日志、数据库、蓝图、错误处理、后台线程。"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from flask import Flask, g, request

from backend.api import register_blueprints
from backend.config.logging_conf import init_logging
from backend.config.settings import APP_NAME, APP_VERSION, settings
from backend.core.errors import register_error_handlers
from backend.core.request_context import new_request_id, set_current_user, set_request_id
from backend.db.migrate import migrate
from backend.db.seed import seed_all
from backend.pages.bp_pages import pages_bp

logger = logging.getLogger(__name__)


def create_app(start_workers: bool = True) -> Flask:
    settings.ensure_dirs()
    init_logging()
    migrate()
    seed_all()

    template_dir = Path(settings.base_dir) / "frontend" / "pages"
    static_dir = Path(settings.base_dir) / "frontend" / "static"
    app = Flask(
        __name__,
        template_folder=str(template_dir),
        static_folder=str(static_dir),
        static_url_path="/static",
    )
    app.config.update(
        SECRET_KEY=settings.secret_key,
        JSON_AS_ASCII=False,
        MAX_CONTENT_LENGTH=(settings.max_upload_mb + 10) * 1024 * 1024,
        TEMPLATES_AUTO_RELOAD=settings.debug,
    )
    app.json.ensure_ascii = False
    app.name = APP_NAME

    register_blueprints(app)
    app.register_blueprint(pages_bp)
    register_error_handlers(app)

    @app.before_request
    def _before_request():
        request_id = request.headers.get("X-Request-Id") or new_request_id()
        g.request_id = request_id
        set_request_id(request_id)
        set_current_user(None)

    @app.after_request
    def _after_request(response):
        response.headers["X-Request-Id"] = g.get("request_id", "")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'",
        )
        return response

    @app.teardown_request
    def _teardown(_exc):
        set_current_user(None)

    @app.context_processor
    def _inject_globals():
        return {"app_version": APP_VERSION, "app_name": APP_NAME}

    if start_workers and not os.environ.get("MONOSTUDIO_NO_WORKER"):
        from backend.jobs.workers import start_worker

        start_worker()

    logger.info("%s v%s 初始化完成，数据目录 %s", APP_NAME, APP_VERSION, settings.data_dir)
    return app
