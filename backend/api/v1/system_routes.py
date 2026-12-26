"""系统接口 /api/v1/system。"""

from __future__ import annotations

from flask import Blueprint

from backend.core.response import ok
from backend.services import system_service

system_bp = Blueprint("system", __name__, url_prefix="/system")


@system_bp.get("/health")
def health():
    return ok(system_service.health())


@system_bp.get("/config")
def config():
    return ok(system_service.config())
