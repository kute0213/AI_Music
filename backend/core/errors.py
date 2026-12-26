"""统一异常与错误码。错误码唯一权威定义见 docs/05-API接口规范.md §3。"""

from __future__ import annotations

import logging

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from backend.core.request_context import get_request_id

logger = logging.getLogger(__name__)

# 业务码 -> 默认 HTTP 状态
ERROR_HTTP: dict[int, int] = {
    40001: 400,
    40002: 400,
    40003: 400,
    40004: 400,
    40005: 400,
    40006: 413,
    40101: 401,
    40102: 401,
    40103: 401,
    40301: 403,
    40302: 403,
    40303: 403,
    40304: 403,
    40401: 404,
    40901: 409,
    40902: 409,
    40903: 409,
    40904: 409,
    42201: 422,
    42901: 429,
    42902: 429,
    42903: 429,
    50000: 500,
    50001: 500,
    50002: 500,
    50003: 500,
    50201: 502,
    50202: 502,
}


class ApiError(Exception):
    """可预期的业务异常，由全局处理器转成统一信封。"""

    def __init__(
        self,
        code: int,
        message: str,
        status: int | None = None,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status or ERROR_HTTP.get(code, 400)
        self.details = details or {}

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "message": self.message,
            "details": self.details,
            "request_id": get_request_id(),
        }


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def _handle_api_error(err: ApiError):
        if err.status >= 500:
            logger.error("api error %s: %s", err.code, err.message)
        return jsonify(err.to_dict()), err.status

    @app.errorhandler(HTTPException)
    def _handle_http_error(err: HTTPException):
        code = 40401 if err.code == 404 else 40001
        if err.code == 404 and not request.path.startswith(("/api/", "/files/")):
            try:
                return render_template("errors/404.html"), 404
            except Exception:
                pass
        payload = {
            "code": code,
            "message": err.description or "请求无法处理",
            "details": {},
            "request_id": get_request_id(),
        }
        return jsonify(payload), err.code or 400

    @app.errorhandler(Exception)
    def _handle_unexpected(err: Exception):
        logger.exception("unhandled error: %s", err)
        payload = {
            "code": 50000,
            "message": "服务器内部错误，请稍后重试",
            "details": {},
            "request_id": get_request_id(),
        }
        return jsonify(payload), 500
