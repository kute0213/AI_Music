"""应用配置：环境变量 > .env > 内置默认值。"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]

APP_NAME = "黑白乐坊"
APP_VERSION = "1.0.0"


def _read_dotenv() -> dict[str, str]:
    """读取根目录 .env（存在时），不覆盖已存在的环境变量。"""
    values: dict[str, str] = {}
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return values
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


_DOTENV = _read_dotenv()


def _get(key: str, default: str = "") -> str:
    if key in os.environ:
        return os.environ[key]
    return _DOTENV.get(key, default)


def _get_bool(key: str, default: bool) -> bool:
    raw = _get(key, "true" if default else "false").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _get_int(key: str, default: int) -> int:
    try:
        return int(_get(key, str(default)))
    except (TypeError, ValueError):
        return default


class Settings:
    """进程级静态配置（可热更项存数据库 settings 表）。"""

    def __init__(self) -> None:
        self.base_dir: Path = BASE_DIR
        self.data_dir: Path = Path(_get("DATA_DIR", str(BASE_DIR / "data"))).expanduser().resolve()
        self.db_path: Path = Path(_get("DB_PATH", str(self.data_dir / "app.db"))).expanduser().resolve()
        self.renders_dir: Path = self.data_dir / "renders"
        self.recordings_dir: Path = self.data_dir / "recordings"
        self.uploads_dir: Path = self.data_dir / "uploads"
        self.logs_dir: Path = self.data_dir / "logs"
        self.tmp_dir: Path = self.data_dir / "tmp"

        self.host: str = _get("HOST", "0.0.0.0")
        self.port: int = _get_int("PORT", 8000)
        self.debug: bool = _get_bool("FLASK_DEBUG", False)
        self.log_level: str = _get("LOG_LEVEL", "INFO").upper()

        self.max_upload_mb: int = _get_int("MAX_UPLOAD_MB", 50)
        self.max_render_seconds: int = _get_int("MAX_RENDER_SECONDS", 480)

        self.ai_provider: str = _get("AI_PROVIDER", "none")
        self.ai_base_url: str = _get("AI_BASE_URL", "")
        self.ai_api_key: str = _get("AI_API_KEY", "")
        self.ai_model: str = _get("AI_MODEL", "")
        self.ai_timeout_sec: int = _get_int("AI_TIMEOUT_SEC", 90)

        self.secret_key: str = self._resolve_secret()

    def _resolve_secret(self) -> str:
        """优先环境变量；否则使用 data/.secret（首次生成）。"""
        env_secret = _get("APP_SECRET", "")
        if env_secret:
            return env_secret
        self.data_dir.mkdir(parents=True, exist_ok=True)
        secret_file = self.data_dir / ".secret"
        if secret_file.exists():
            value = secret_file.read_text(encoding="utf-8").strip()
            if value:
                return value
        value = secrets.token_hex(32)
        secret_file.write_text(value, encoding="utf-8")
        try:
            secret_file.chmod(0o600)
        except OSError:
            pass
        return value

    def ensure_dirs(self) -> None:
        for path in (
            self.data_dir,
            self.renders_dir,
            self.recordings_dir,
            self.uploads_dir,
            self.logs_dir,
            self.tmp_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
