"""统一响应信封。"""

from __future__ import annotations

from typing import Any

from flask import jsonify

from backend.core.request_context import get_request_id


def ok(data: Any = None, status: int = 200):
    """成功响应：code=0。"""
    return (
        jsonify(
            {
                "code": 0,
                "message": "ok",
                "data": data if data is not None else {},
                "request_id": get_request_id(),
            }
        ),
        status,
    )


def created(data: Any = None):
    return ok(data, status=201)


def no_content():
    return "", 204


def paginated(items: list, page: int, size: int, total: int):
    pages = (total + size - 1) // size if size else 0
    return ok({"items": items, "page": page, "size": size, "total": total, "pages": pages})
