"""时间工具：统一 UTC ISO8601，并提供固定 UTC+8 的本地日期。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

# 自部署环境（尤其 Windows）不一定有 tzdata，固定东八区偏移即可
LOCAL_TZ = timezone(timedelta(hours=8))


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def local_now() -> datetime:
    return datetime.now(LOCAL_TZ)


def local_day() -> str:
    """本地日期前缀（YYYY-MM-DD），用于每日 AI 配额统计。"""
    return local_now().strftime("%Y-%m-%d")


def utc_now_iso() -> str:
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_after(seconds: int) -> str:
    return (utc_now() + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        clean = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(clean)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def is_expired(value: str | None) -> bool:
    parsed = parse_iso(value)
    return bool(parsed and parsed <= utc_now())
