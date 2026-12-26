"""乐器接口 /api/v1/instruments。"""

from __future__ import annotations

from flask import Blueprint, send_file

from backend.core.response import ok
from backend.core.validators import query_int
from backend.services import instrument_service

instruments_bp = Blueprint("instruments", __name__, url_prefix="/instruments")


@instruments_bp.get("")
def list_all():
    from flask import request

    family = (request.args.get("family") or "").strip()
    q = (request.args.get("q") or "").strip()
    enabled_only = request.args.get("enabled_only") in {"1", "true", "yes"}
    return ok(
        {
            "items": instrument_service.list_all(family=family, q=q, enabled_only=enabled_only),
            "families": instrument_service.families(),
        }
    )


@instruments_bp.get("/families")
def families():
    return ok({"items": instrument_service.families()})


@instruments_bp.get("/drum-kit")
def drum_kit():
    return ok({"items": instrument_service.drum_kit()})


@instruments_bp.get("/<instrument_id>")
def detail(instrument_id: str):
    return ok({"instrument": instrument_service.detail(instrument_id)})


@instruments_bp.get("/<instrument_id>/preview.wav")
def preview(instrument_id: str):
    from flask import request

    pitch = (request.args.get("note") or "C4").strip()
    duration = float(request.args.get("duration") or 2.0)
    velocity = query_int("velocity", 96, min_value=1, max_value=127)
    path = instrument_service.preview_wav(instrument_id, pitch, duration, velocity)
    response = send_file(path, mimetype="audio/wav", max_age=0, conditional=False)
    response.headers["Cache-Control"] = "no-store"
    return response
