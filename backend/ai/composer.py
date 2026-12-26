"""AI 编排：Provider 调用、修复重试、本地降级。"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from backend.ai import fallback, prompts, schema
from backend.ai.provider import AIProviderError, ProviderConfig, chat_json
from backend.audio.score import Score

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3


@dataclass
class AIResult:
    score: dict[str, Any]
    provider: str
    model: str
    degraded: bool
    warnings: list[str] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    error: str | None = None


def generate(
    config: ProviderConfig,
    payload: dict[str, Any],
    *,
    mode: str = "compose",
    base_score: dict[str, Any] | None = None,
    auto_fallback: bool = True,
) -> AIResult:
    started = time.time()
    if mode == "compose":
        user_prompt = prompts.compose_prompt(payload)
    elif mode == "variation":
        user_prompt = prompts.variation_prompt(payload, prompts.score_summary(base_score or {}))
    else:
        user_prompt = prompts.harmonize_prompt(payload, prompts.score_summary(base_score or {}))

    if config.available:
        messages = [
            {"role": "system", "content": prompts.system_prompt()},
            {"role": "user", "content": user_prompt},
        ]
        last_error: str | None = None
        last_text = ""
        last_finish = ""
        usage = {"tokens_in": 0, "tokens_out": 0, "model": config.model}
        for attempt in range(MAX_ATTEMPTS):
            try:
                text, usage = chat_json(
                    config, messages, temperature=0.8 if attempt == 0 else 0.3
                )
                last_text = text
                last_finish = str(usage.get("finish_reason") or "")
                score, warnings = schema.parse_and_check(text)
                return AIResult(
                    score=score,
                    provider=config.provider,
                    model=usage.get("model") or config.model,
                    degraded=False,
                    warnings=warnings[:8],
                    tokens_in=int(usage.get("tokens_in", 0)),
                    tokens_out=int(usage.get("tokens_out", 0)),
                    latency_ms=int((time.time() - started) * 1000),
                )
            except schema.AIParseError as exc:
                last_error = str(exc)
                logger.warning(
                    "AI 输出校验失败（第 %s 次，finish_reason=%s）：%s；模型原始输出（前 800 字）：%s",
                    attempt + 1,
                    last_finish or "unknown",
                    last_error,
                    last_text[:800].replace("\n", " "),
                )
                logger.debug("AI 原始输出全文：%s", last_text)
                messages.append({"role": "assistant", "content": text[:4000]})
                messages.append(
                    {"role": "user", "content": schema.repair_message(exc.errors or [str(exc)])}
                )
            except AIProviderError as exc:
                last_error = str(exc)
                if exc.raw:
                    last_text = exc.raw
                logger.warning("AI 上游失败：%s", last_error)
                break

        if not auto_fallback:
            reason = last_error or "AI 生成失败"
            if last_finish == "length":
                reason = "模型输出被截断（服务商侧的长度上限），未产出完整 JSON"
            raise AIProviderError(reason, kind="parse", raw=last_text)

    result = _fallback_result(payload, mode, base_score)
    result.latency_ms = int((time.time() - started) * 1000)
    result.degraded = True
    result.provider = config.provider if config.available else "none"
    result.model = config.model if config.available else ""
    if config.available:
        result.warnings.append("AI 服务不可用或输出不合规，已使用本地规则生成")
    else:
        result.warnings.append("未配置 AI 服务，使用本地规则生成")
    return result


def _fallback_result(
    payload: dict[str, Any], mode: str, base_score: dict[str, Any] | None
) -> AIResult:
    if mode == "variation" and base_score:
        score = fallback.variation_locally(base_score, payload)
    elif mode == "harmonize" and base_score:
        score = fallback.harmonize_locally(base_score, payload)
    else:
        score = fallback.compose_locally(payload)
    normalized = Score.from_dict(score)
    return AIResult(
        score=normalized.to_dict(),
        provider="none",
        model="",
        degraded=True,
        warnings=normalized.warnings[:8],
    )
