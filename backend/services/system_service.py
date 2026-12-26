"""系统状态与公开配置。"""

from __future__ import annotations

import time
from typing import Any

from backend.audio.encoder import ffmpeg_available, ffmpeg_version
from backend.config.settings import APP_NAME, APP_VERSION, settings
from backend.db.connection import scalar
from backend.services import settings_service

STARTED_AT = time.time()


def health() -> dict[str, Any]:
    db_ok = True
    try:
        scalar("SELECT 1")
    except Exception:
        db_ok = False
    config = settings_service.ai_config()
    return {
        "status": "ok" if db_ok and ffmpeg_available() else "degraded",
        "name": APP_NAME,
        "version": APP_VERSION,
        "db": "ok" if db_ok else "error",
        "ffmpeg": ffmpeg_version(),
        "ai": {"provider": config.provider, "available": config.available},
        "uptime_sec": int(time.time() - STARTED_AT),
        "debug": settings.debug,
    }


def config() -> dict[str, Any]:
    public = settings_service.public_config()
    public["version"] = APP_VERSION
    public["app_name"] = APP_NAME
    return public
