"""本地偏好设置：数据库覆盖环境变量，密钥掩码。"""

from __future__ import annotations

from typing import Any

from backend.ai.provider import DEFAULT_BASE_URLS, ProviderConfig
from backend.config.settings import settings
from backend.db.repositories import setting_repo
from backend.utils.text import mask_secret

EDITABLE_KEYS = {
    "ai_provider",
    "ai_base_url",
    "ai_model",
    "ai_api_key",
    "ai_timeout_sec",
    "ai_auto_fallback",
    "use_soundfont",
    "max_upload_mb",
    "max_render_seconds",
}
SECRET_KEYS = {"ai_api_key"}


def get(key: str, default: str = "") -> str:
    return setting_repo.get(key, default)


def get_int(key: str, default: int) -> int:
    try:
        return int(setting_repo.get(key, str(default)))
    except (TypeError, ValueError):
        return default


def get_bool(key: str, default: bool) -> bool:
    raw = setting_repo.get(key, "1" if default else "0").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def max_upload_bytes() -> int:
    return get_int("max_upload_mb", settings.max_upload_mb) * 1024 * 1024


def max_render_seconds() -> int:
    return get_int("max_render_seconds", settings.max_render_seconds)


def ai_config() -> ProviderConfig:
    provider = get("ai_provider", settings.ai_provider) or "none"
    base_url = get("ai_base_url", settings.ai_base_url) or DEFAULT_BASE_URLS.get(provider, "")
    api_key = get("ai_api_key", "") or settings.ai_api_key
    model = get("ai_model", settings.ai_model) or settings.ai_model
    timeout = get_int("ai_timeout_sec", settings.ai_timeout_sec)
    return ProviderConfig(
        provider=provider.strip().lower(),
        base_url=base_url.strip(),
        api_key=api_key.strip(),
        model=model.strip(),
        timeout=max(10, min(180, timeout)),
    )


def ai_auto_fallback() -> bool:
    return get_bool("ai_auto_fallback", True)


def settings_payload() -> dict[str, Any]:
    values = setting_repo.get_all(include_secret=True)
    result: dict[str, Any] = {}
    for key, item in values.items():
        value = item["value"]
        if key in SECRET_KEYS:
            result[key] = mask_secret(value)
            result[f"{key}_set"] = bool(value)
        else:
            result[key] = value
    return result


def public_config() -> dict[str, Any]:
    return {
        "max_upload_mb": get_int("max_upload_mb", settings.max_upload_mb),
        "max_render_seconds": max_render_seconds(),
    }


def update(values: dict[str, Any]) -> list[str]:
    """批量更新白名单键，返回实际更新的键。"""
    clean: dict[str, str] = {}
    for key, value in values.items():
        if key not in EDITABLE_KEYS:
            continue
        if key in SECRET_KEYS and isinstance(value, str) and value.startswith("****"):
            continue  # 掩码占位不覆盖真实密钥
        if isinstance(value, bool):
            clean[key] = "1" if value else "0"
        else:
            clean[key] = str(value)
    if clean:
        setting_repo.set_many(clean, SECRET_KEYS)
    return list(clean.keys())
