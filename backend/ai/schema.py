"""AI 输出解析、校验与结构修复。"""

from __future__ import annotations

import json
import re
from typing import Any

from backend.audio.score import collect_errors, normalize_score


class AIParseError(ValueError):
    def __init__(self, message: str, errors: list[str] | None = None) -> None:
        self.errors = errors or []
        super().__init__(message)


_FENCE_RE = re.compile(r"```(?:json)?", re.IGNORECASE)


def strip_code_fence(text: str) -> str:
    return _FENCE_RE.sub("", text or "").replace("```", "").strip()


def extract_json_object(text: str) -> dict[str, Any]:
    """从模型输出中截取乐谱 JSON 对象。

    输出可能夹带推理文本，甚至被长度截断；逐个 `{` 尝试解析，
    只接受含 `schema` / `tracks` 的对象，避免把截断后的片段（如 settings）当成乐谱。
    """
    cleaned = strip_code_fence(text)
    decoder = json.JSONDecoder()
    used = 0
    for start, char in enumerate(cleaned):
        if char != "{":
            continue
        used += 1
        if used > 40:
            break
        for candidate in (cleaned[start:], _remove_trailing_commas(cleaned[start:])):
            try:
                value, _end = decoder.raw_decode(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict) and ("schema" in value or "tracks" in value):
                return value
            break
    if "{" not in cleaned:
        raise AIParseError("输出中没有 JSON 对象")
    raise AIParseError("JSON 不完整或缺少 score/v1 结构")


def _remove_trailing_commas(text: str) -> str:
    return re.sub(r",\s*([}\]])", r"\1", text)


def validate_payload(payload: Any) -> list[str]:
    return collect_errors(payload)


def normalize_payload(payload: Any) -> tuple[dict[str, Any], list[str]]:
    """结构校验 + 归一化；结构错误过多时抛 AIParseError。"""
    errors = validate_payload(payload)
    fatal = [error for error in errors if "必须" in error and ("schema" in error or "tracks" in error)]
    if fatal:
        raise AIParseError("；".join(fatal[:4]), errors)
    score, warnings = normalize_score(payload)
    return score, errors + warnings


def repair_message(errors: list[str]) -> str:
    detail = "\n".join(f"- {error}" for error in errors[:10])
    return (
        "你输出的 JSON 存在以下问题：\n"
        f"{detail}\n"
        "请仅输出修正后的完整 JSON（不要解释、不要代码块），且必须满足 score/v1。"
    )


def parse_and_check(text: str) -> tuple[dict[str, Any], list[str]]:
    payload = extract_json_object(text)
    return normalize_payload(payload)
