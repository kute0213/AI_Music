"""日志初始化：控制台 + 轮转文件，日志带 request_id。"""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

from backend.config.settings import settings
from backend.core.request_context import get_request_id


class RequestIdFilter(logging.Filter):
    """把当前请求 id 注入日志记录。"""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id() or "-"
        return True


def init_logging() -> None:
    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = settings.logs_dir / "app.log"

    root = logging.getLogger()
    if getattr(root, "_monostudio_configured", False):
        return
    root.setLevel(getattr(logging, settings.log_level, logging.INFO))

    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    request_filter = RequestIdFilter()

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.addFilter(request_filter)

    file_handler = logging.handlers.RotatingFileHandler(
        log_file, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    file_handler.addFilter(request_filter)

    root.addHandler(console)
    root.addHandler(file_handler)
    root._monostudio_configured = True  # type: ignore[attr-defined]

    _quiet_noisy_loggers()


def _quiet_noisy_loggers() -> None:
    logging.getLogger("werkzeug").setLevel(logging.WARNING)


def get_log_dir() -> Path:
    return settings.logs_dir
