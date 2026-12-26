"""请求参数校验器：失败统一抛 ApiError(40003)。"""

from __future__ import annotations

from typing import Any

from flask import request

from backend.core.errors import ApiError


def json_body() -> dict[str, Any]:
    """读取 JSON 请求体，非法 JSON 返回 40002。"""
    data = request.get_json(silent=True)
    if data is None:
        if not request.data:
            return {}
        raise ApiError(40002, "请求体不是合法的 JSON")
    if not isinstance(data, dict):
        raise ApiError(40002, "请求体必须是 JSON 对象")
    return data


def get_str(
    data: dict,
    field: str,
    *,
    required: bool = True,
    min_len: int = 0,
    max_len: int = 2000,
    default: str = "",
    allow_empty: bool = True,
) -> str:
    value = data.get(field, default)
    if value is None:
        value = default
    if not isinstance(value, str):
        raise ApiError(40003, f"字段 {field} 必须是字符串", details={"field": field})
    value = value.strip()
    if required and not value:
        raise ApiError(40003, f"字段 {field} 不能为空", details={"field": field})
    if not allow_empty and not value:
        raise ApiError(40003, f"字段 {field} 不能为空", details={"field": field})
    if len(value) < min_len:
        raise ApiError(40003, f"字段 {field} 至少 {min_len} 个字符", details={"field": field})
    if len(value) > max_len:
        raise ApiError(40003, f"字段 {field} 最多 {max_len} 个字符", details={"field": field})
    return value


def get_int(
    data: dict,
    field: str,
    *,
    default: int | None = None,
    min_value: int | None = None,
    max_value: int | None = None,
    required: bool = False,
) -> int | None:
    if field not in data or data.get(field) is None:
        if required:
            raise ApiError(40003, f"缺少字段 {field}", details={"field": field})
        return default
    try:
        value = int(data[field])
    except (TypeError, ValueError) as exc:
        raise ApiError(40003, f"字段 {field} 必须是整数", details={"field": field}) from exc
    if min_value is not None and value < min_value:
        raise ApiError(40003, f"字段 {field} 不能小于 {min_value}", details={"field": field})
    if max_value is not None and value > max_value:
        raise ApiError(40003, f"字段 {field} 不能大于 {max_value}", details={"field": field})
    return value


def get_bool(data: dict, field: str, default: bool = False) -> bool:
    value = data.get(field, default)
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return default


def get_list(data: dict, field: str, *, max_items: int = 32) -> list:
    value = data.get(field, [])
    if value is None:
        return []
    if not isinstance(value, list):
        raise ApiError(40003, f"字段 {field} 必须是数组", details={"field": field})
    if len(value) > max_items:
        raise ApiError(40003, f"字段 {field} 最多 {max_items} 项", details={"field": field})
    return value


def query_int(name: str, default: int, *, min_value: int = 0, max_value: int = 10000) -> int:
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ApiError(40003, f"参数 {name} 必须是整数", details={"field": name}) from exc
    return max(min_value, min(max_value, value))


def pagination() -> tuple[int, int]:
    page = query_int("page", 1, min_value=1)
    size = query_int("size", 20, min_value=1, max_value=100)
    return page, size
