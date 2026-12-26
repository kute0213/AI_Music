"""AI 服务：配额、并发、降级、记录。"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from typing import Any

from backend.ai import composer, prompts, schema
from backend.ai import provider
from backend.ai.provider import AIProviderError
from backend.audio.score import Score, ScoreValidationError
from backend.core.errors import ApiError
from backend.db.repositories import ai_repo, chat_repo, project_repo
from backend.services import instrument_service, project_service, settings_service

logger = logging.getLogger(__name__)

_busy_lock = threading.Lock()
_busy_users: set[int] = set()
MAX_PROMPT_LENGTH = 500


def status(user: dict[str, Any]) -> dict[str, Any]:
    config = settings_service.ai_config()
    return {
        "provider": config.provider,
        "model": config.model,
        "available": config.available,
        "degraded": not config.available,
        "styles": prompts.STYLE_NAMES,
        "instruments": prompts.instrument_options(),
    }


def _acquire(user_id: int) -> None:
    with _busy_lock:
        if user_id in _busy_users:
            raise ApiError(42903, "已有生成任务进行中，请稍候")
        _busy_users.add(user_id)


def _release(user_id: int) -> None:
    with _busy_lock:
        _busy_users.discard(user_id)


def _sanitize(score: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """把禁用乐器替换为钢琴，保证可渲染。"""
    enabled = instrument_service.enabled_ids()
    warnings: list[str] = []
    tracks = []
    for track in score.get("tracks", []):
        instrument = track.get("instrument")
        if instrument not in enabled:
            warnings.append(f"乐器 {instrument} 已禁用，已替换为三角钢琴")
            track = dict(track)
            track["instrument"] = "keys_piano_grand"
        tracks.append(track)
    score = dict(score)
    score["tracks"] = tracks
    normalized = Score.from_dict(score)
    return normalized.to_dict(), warnings


def _record(
    user: dict[str, Any],
    mode: str,
    prompt: str,
    params: dict[str, Any],
    *,
    status_value: str,
    result: composer.AIResult | None,
    error: str | None = None,
) -> None:
    ai_repo.create(
        gen_id=uuid.uuid4().hex,
        user_id=user["id"],
        mode=mode,
        prompt=prompt[:MAX_PROMPT_LENGTH],
        params_json=json.dumps(params, ensure_ascii=False)[:2000],
        status=status_value,
        provider=(result.provider if result else "none"),
        model=(result.model if result else ""),
        tokens_in=(result.tokens_in if result else 0),
        tokens_out=(result.tokens_out if result else 0),
        latency_ms=(result.latency_ms if result else 0),
        error=error,
    )


def _run(
    user: dict[str, Any],
    *,
    mode: str,
    payload: dict[str, Any],
    base_score: dict[str, Any] | None = None,
) -> dict[str, Any]:
    _acquire(user["id"])
    config = settings_service.ai_config()
    prompt = str(payload.get("prompt") or "")
    try:
        try:
            result = composer.generate(
                config,
                payload,
                mode=mode,
                base_score=base_score,
                auto_fallback=settings_service.ai_auto_fallback(),
            )
        except AIProviderError as exc:
            raw = (getattr(exc, "raw", "") or "")[:4000]
            record_error = str(exc)
            if raw:
                record_error += f" | 模型原始输出：{raw[:500]}"
            _record(user, mode, prompt, payload, status_value="failed", result=None, error=record_error)
            raise ApiError(
                50201,
                f"AI 服务暂时不可用：{exc}",
                details={"kind": exc.kind, "raw": raw},
            ) from exc
        except ScoreValidationError as exc:
            _record(user, mode, prompt, payload, status_value="failed", result=None, error="；".join(exc.errors))
            raise ApiError(50202, "AI 返回的乐谱无法解析，请重试") from exc

        sanitized, extra_warnings = _sanitize(result.score)
        result.warnings = list(dict.fromkeys(result.warnings + extra_warnings))[:8]
        _record(
            user,
            mode,
            prompt,
            payload,
            status_value="degraded" if result.degraded else "success",
            result=result,
        )
        return {
            "score": sanitized,
            "meta": {
                "provider": result.provider,
                "model": result.model,
                "latency_ms": result.latency_ms,
                "degraded": result.degraded,
                "warnings": result.warnings,
                "tokens_in": result.tokens_in,
                "tokens_out": result.tokens_out,
            },
        }
    finally:
        _release(user["id"])


def _base_score(user: dict[str, Any], project_id: int) -> dict[str, Any]:
    row = project_repo.get(int(project_id))
    if not row:
        raise ApiError(40401, "项目不存在")
    if row["user_id"] != user["id"]:
        raise ApiError(40301, "无权访问该项目")
    return json.loads(row["score_json"])


def compose(user: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    prompt = str(payload.get("prompt") or "").strip()
    if not prompt:
        raise ApiError(40003, "请填写创作描述", details={"field": "prompt"})
    if len(prompt) > MAX_PROMPT_LENGTH:
        raise ApiError(40003, f"创作描述最多 {MAX_PROMPT_LENGTH} 字", details={"field": "prompt"})
    style = payload.get("style") or "流行"
    if style not in prompts.STYLE_PRESETS:
        raise ApiError(40003, "不支持的音乐风格", details={"field": "style"})
    instruments = payload.get("instruments") or []
    if not isinstance(instruments, list):
        raise ApiError(40003, "instruments 必须是数组", details={"field": "instruments"})
    for instrument_id in instruments:
        instrument_service.require_enabled(str(instrument_id))
    result = _run(user, mode="compose", payload=payload)
    title = str(payload.get("title") or prompt)[:40]
    project = project_service.create_from_score(user, title, result["score"])["project"]
    result["project_id"] = project["id"]
    result["title"] = project["title"]
    return result


def variation(user: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    project_id = payload.get("project_id")
    if not project_id:
        raise ApiError(40003, "缺少 project_id", details={"field": "project_id"})
    scope = payload.get("scope") or "melody"
    if scope not in {"melody", "rhythm", "arrangement", "all"}:
        raise ApiError(40003, "变奏维度不合法", details={"field": "scope"})
    base = _base_score(user, int(project_id))
    payload.setdefault("prompt", "变奏")
    return _run(user, mode="variation", payload=payload, base_score=base)


def harmonize(user: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    project_id = payload.get("project_id")
    if not project_id:
        raise ApiError(40003, "缺少 project_id", details={"field": "project_id"})
    base = _base_score(user, int(project_id))
    payload.setdefault("prompt", "配和声")
    return _run(user, mode="harmonize", payload=payload, base_score=base)


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _clean_messages(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list) or not raw:
        raise ApiError(40003, "缺少对话内容", details={"field": "messages"})
    cleaned: list[dict[str, str]] = []
    for item in raw[-24:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = str(item.get("content") or "").strip()
        if role not in {"user", "assistant"} or not content:
            continue
        cleaned.append({"role": role, "content": content[:4000]})
    if not cleaned or cleaned[-1]["role"] != "user":
        raise ApiError(40003, "请先输入你的需求", details={"field": "messages"})
    return cleaned


def chat_stream(user: dict[str, Any], payload: dict[str, Any]):
    """对话式改谱：SSE 流式返回说明文本，结束时写入项目并回传乐谱。"""
    messages_in = _clean_messages(payload.get("messages"))
    settings_in = payload.get("settings") if isinstance(payload.get("settings"), dict) else {}
    style = settings_in.get("style")
    if style and style not in prompts.STYLE_PRESETS:
        raise ApiError(40003, "不支持的音乐风格", details={"field": "style"})
    instruments = settings_in.get("instruments") or []
    if not isinstance(instruments, list):
        raise ApiError(40003, "instruments 必须是数组", details={"field": "instruments"})
    for instrument_id in instruments:
        instrument_service.require_enabled(str(instrument_id))

    project_id = payload.get("project_id")
    if not project_id:
        raise ApiError(40003, "请先创建或选择项目", details={"field": "project_id"})
    base = _base_score(user, int(project_id))
    project_id = int(project_id)

    config = settings_service.ai_config()
    messages = [
        {"role": "system", "content": prompts.chat_system_prompt()},
        {"role": "system", "content": prompts.chat_context(base, settings_in)},
        *messages_in,
    ]
    prompt_text = messages_in[-1]["content"]

    _acquire(user["id"])

    def generator():
        started = time.time()
        buffer: list[str] = []
        chat_repo.add(user["id"], project_id, "user", prompt_text)
        try:
            if not config.available:
                yield _sse("error", {"message": "未配置 AI 服务，请先到设置填写 Provider 与 API Key", "kind": "config"})
                return
            yield _sse("start", {"provider": config.provider, "model": config.model, "project_id": project_id or None})
            try:
                for delta in provider.stream_chat(config, messages):
                    buffer.append(delta)
                    yield _sse("delta", {"text": delta})
            except AIProviderError as exc:
                _record(user, "chat", prompt_text, payload, status_value="failed", result=None, error=str(exc))
                yield _sse("error", {"message": str(exc), "kind": exc.kind})
                return

            text = "".join(buffer)
            try:
                score, warnings = schema.parse_and_check(text)
            except (schema.AIParseError, ScoreValidationError) as exc:
                _record(user, "chat", prompt_text, payload, status_value="failed", result=None, error=str(exc))
                yield _sse(
                    "error",
                    {"message": f"AI 返回的乐谱无法解析：{exc}", "kind": "parse", "raw": text[:4000]},
                )
                return

            sanitized, extra_warnings = _sanitize(score)
            all_warnings = list(dict.fromkeys(warnings + extra_warnings))[:8]
            title = str(payload.get("title") or "").strip() or None
            project = project_service.replace_score(user, project_id, sanitized, title=title)["project"]
            chat_repo.add(user["id"], project_id, "assistant", text)
            _record(
                user,
                "chat",
                prompt_text,
                payload,
                status_value="success",
                result=composer.AIResult(
                    score=sanitized,
                    provider=config.provider,
                    model=config.model,
                    degraded=False,
                    warnings=all_warnings,
                    latency_ms=int((time.time() - started) * 1000),
                ),
            )
            yield _sse(
                "done",
                {
                    "project_id": project["id"],
                    "title": project["title"],
                    "score": sanitized,
                    "warnings": all_warnings,
                    "latency_ms": int((time.time() - started) * 1000),
                    "created": False,
                },
            )
        except ApiError as exc:
            yield _sse("error", {"message": exc.message, "code": exc.code, "kind": "app"})
        except Exception as exc:  # noqa: BLE001 - 兜底，避免流断在无提示状态
            logger.exception("AI 对话流异常")
            yield _sse("error", {"message": f"服务端异常：{exc}", "kind": "app"})
        finally:
            _release(user["id"])

    return generator()


def chat_history(user: dict[str, Any], project_id: int) -> dict[str, Any]:
    """返回某项目的对话记录（校验归属）。"""
    _base_score(user, int(project_id))
    return {"items": chat_repo.list_by_project(int(project_id), 100)}


def history(user: dict[str, Any], page: int, size: int) -> dict[str, Any]:
    rows, total = ai_repo.list_by_user(user["id"], page=page, size=size)
    items = []
    for row in rows:
        try:
            params = json.loads(row.get("params_json") or "{}")
        except json.JSONDecodeError:
            params = {}
        items.append(
            {
                "id": row["id"],
                "mode": row["mode"],
                "prompt": row["prompt"][:200],
                "status": row["status"],
                "provider": row["provider"],
                "model": row["model"],
                "latency_ms": row["latency_ms"],
                "style": params.get("style", ""),
                "created_at": row["created_at"],
            }
        )
    return {
        "items": items,
        "page": page,
        "size": size,
        "total": total,
        "pages": (total + size - 1) // size,
    }
