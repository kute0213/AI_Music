"""AI 生成记录仓储。"""

from __future__ import annotations

from typing import Any

from backend.db.connection import execute, query_all, query_one, scalar
from backend.utils.timeutil import utc_now_iso


def create(
    gen_id: str,
    user_id: int,
    mode: str,
    prompt: str,
    params_json: str,
    status: str,
    provider: str,
    model: str,
    tokens_in: int,
    tokens_out: int,
    latency_ms: int,
    error: str | None,
) -> None:
    execute(
        "INSERT INTO ai_generations (id, user_id, mode, prompt, params_json, status, provider, "
        "model, tokens_in, tokens_out, latency_ms, error, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            gen_id,
            user_id,
            mode,
            prompt,
            params_json,
            status,
            provider,
            model,
            tokens_in,
            tokens_out,
            latency_ms,
            error,
            utc_now_iso(),
        ),
    )


def get(gen_id: str) -> dict[str, Any] | None:
    return query_one("SELECT * FROM ai_generations WHERE id = ?", (gen_id,))


def list_by_user(user_id: int, page: int = 1, size: int = 20) -> tuple[list[dict[str, Any]], int]:
    total = int(scalar("SELECT COUNT(*) FROM ai_generations WHERE user_id = ?", (user_id,)))
    rows = query_all(
        "SELECT id, mode, prompt, params_json, status, provider, model, latency_ms, created_at "
        "FROM ai_generations WHERE user_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
        (user_id, size, (page - 1) * size),
    )
    return rows, total

