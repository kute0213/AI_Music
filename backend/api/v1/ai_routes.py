"""AI 接口 /api/v1/ai。"""

from __future__ import annotations

from flask import Blueprint, Response, request, stream_with_context

from backend.core.request_context import get_current_user
from backend.core.response import ok, paginated
from backend.core.security import require_auth
from backend.core.validators import get_int, json_body, pagination
from backend.services import ai_service

ai_bp = Blueprint("ai", __name__, url_prefix="/ai")


@ai_bp.get("/status")
@require_auth
def status():
    return ok(ai_service.status(get_current_user()))


@ai_bp.post("/compose")
@require_auth
def compose():
    return ok(ai_service.compose(get_current_user(), json_body()))


@ai_bp.post("/variation")
@require_auth
def variation():
    return ok(ai_service.variation(get_current_user(), json_body()))


@ai_bp.post("/harmonize")
@require_auth
def harmonize():
    return ok(ai_service.harmonize(get_current_user(), json_body()))


@ai_bp.post("/chat")
@require_auth
def chat():
    """对话式创作/改谱，SSE 流式返回。"""
    stream = ai_service.chat_stream(get_current_user(), json_body())
    return Response(
        stream_with_context(stream),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@ai_bp.get("/chat/history")
@require_auth
def chat_history():
    project_id = get_int(request.args, "project_id", min_value=1, required=True)
    return ok(ai_service.chat_history(get_current_user(), project_id))


@ai_bp.get("/history")
@require_auth
def history():
    page, size = pagination()
    data = ai_service.history(get_current_user(), page, size)
    return paginated(data["items"], data["page"], data["size"], data["total"])
