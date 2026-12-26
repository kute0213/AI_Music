"""AI Provider：OpenAI 兼容 Chat Completions（标准库 urllib）。"""

from __future__ import annotations

import json
import logging
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass

logger = logging.getLogger(__name__)

DEFAULT_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "deepseek": "https://api.deepseek.com/v1",
}


class AIProviderError(RuntimeError):
    """上游调用失败；kind 为 timeout / http / parse / config，raw 保留模型原始输出。"""

    def __init__(self, message: str, kind: str = "http", status: int = 0, raw: str = "") -> None:
        self.kind = kind
        self.status = status
        self.raw = raw
        super().__init__(message)


@dataclass
class ProviderConfig:
    provider: str = "none"
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    timeout: int = 90

    @property
    def available(self) -> bool:
        return self.provider != "none" and bool(self.api_key) and bool(self.base_url) and bool(self.model)

    def masked_key(self) -> str:
        if not self.api_key:
            return ""
        if len(self.api_key) <= 4:
            return "*" * len(self.api_key)
        return "****" + self.api_key[-4:]


def _endpoint(base_url: str) -> str:
    clean = base_url.rstrip("/")
    if clean.endswith("/chat/completions"):
        return clean
    return clean + "/chat/completions"


def chat_json(
    config: ProviderConfig,
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.8,
    max_tokens: int | None = None,
) -> tuple[str, dict]:
    """调用上游并返回 (文本内容, 用量信息)。

    max_tokens 为 None 时不发送该字段，输出长度完全交给服务商决定。
    """
    if not config.available:
        raise AIProviderError("AI 服务未配置", kind="config")

    body: dict = {
        "model": config.model,
        "messages": messages,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
    }
    if max_tokens:
        body["max_tokens"] = max_tokens
    try:
        return _post(config, body)
    except AIProviderError as exc:
        if exc.status == 400 and "response_format" in str(exc):
            body.pop("response_format", None)
            return _post(config, body)
        raise


def _post(config: ProviderConfig, body: dict) -> tuple[str, dict]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        _endpoint(config.base_url),
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=config.timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        except OSError:
            pass
        raise AIProviderError(f"上游返回 {exc.code}: {detail}", kind="http", status=exc.code) from exc
    except (socket.timeout, TimeoutError) as exc:
        raise AIProviderError("上游请求超时", kind="timeout") from exc
    except urllib.error.URLError as exc:
        raise AIProviderError(f"无法连接上游: {exc.reason}", kind="http") from exc
    except OSError as exc:
        raise AIProviderError(f"网络错误: {exc}", kind="http") from exc

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AIProviderError("上游返回内容不是 JSON", kind="parse") from exc

    choices = payload.get("choices") or []
    if not choices:
        raise AIProviderError("上游未返回 choices", kind="parse")
    choice = choices[0]
    message = choice.get("message") or {}
    finish_reason = choice.get("finish_reason") or ""
    content = message.get("content")
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    if not isinstance(content, str) or not content.strip():
        reasoning = message.get("reasoning_content")
        if isinstance(reasoning, str) and reasoning.strip():
            content = reasoning
    if not isinstance(content, str) or not content.strip():
        model = payload.get("model") or config.model
        hint = "请检查模型名是否正确，以及该模型是否支持 JSON 输出"
        if finish_reason == "length":
            hint = "输出被服务商的长度上限截断，可减少小节/轨道数后重试"
        raise AIProviderError(
            f"上游返回内容为空（模型 {model}，finish_reason={finish_reason or 'unknown'}）。{hint}",
            kind="parse",
        )

    usage = payload.get("usage") or {}
    return content, {
        "tokens_in": int(usage.get("prompt_tokens") or 0),
        "tokens_out": int(usage.get("completion_tokens") or 0),
        "model": payload.get("model") or config.model,
        "finish_reason": finish_reason,
    }


def stream_chat(
    config: ProviderConfig,
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.8,
) -> Iterator[str]:
    """流式调用上游，逐段产出文本增量（SSE）。

    返回生成器；网络/HTTP 错误在开始产出前抛出 AIProviderError。
    """
    if not config.available:
        raise AIProviderError("AI 服务未配置", kind="config")

    body = {
        "model": config.model,
        "messages": messages,
        "temperature": temperature,
        "stream": True,
    }
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        _endpoint(config.base_url),
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
            "Accept": "text/event-stream",
        },
    )
    try:
        response = urllib.request.urlopen(request, timeout=config.timeout)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        except OSError:
            pass
        raise AIProviderError(f"上游返回 {exc.code}: {detail}", kind="http", status=exc.code) from exc
    except (socket.timeout, TimeoutError) as exc:
        raise AIProviderError("上游请求超时", kind="timeout") from exc
    except urllib.error.URLError as exc:
        raise AIProviderError(f"无法连接上游: {exc.reason}", kind="http") from exc
    except OSError as exc:
        raise AIProviderError(f"网络错误: {exc}", kind="http") from exc

    def iterator():
        try:
            with response:
                content_type = (response.headers.get("Content-Type") or "").lower()
                if "event-stream" not in content_type:
                    # 部分网关忽略 stream=true，直接返回一个完整 JSON；按片段吐出保证前端仍有过程反馈
                    raw = response.read().decode("utf-8", errors="replace")
                    piece = ""
                    try:
                        payload = json.loads(raw)
                        choices = payload.get("choices") or []
                        if choices:
                            message = choices[0].get("message") or {}
                            value = message.get("content")
                            if isinstance(value, str):
                                piece = value
                    except json.JSONDecodeError:
                        piece = ""
                    if not piece:
                        raise AIProviderError("上游未返回可用的流式内容", kind="parse")
                    for start in range(0, len(piece), 80):
                        yield piece[start : start + 80]
                        time.sleep(0.015)
                    return
                for raw_line in response:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    chunk = line[5:].strip()
                    if chunk == "[DONE]":
                        break
                    try:
                        payload = json.loads(chunk)
                    except json.JSONDecodeError:
                        continue
                    choices = payload.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    piece = delta.get("content")
                    if not piece:
                        piece = (choices[0].get("message") or {}).get("content")
                    if isinstance(piece, str) and piece:
                        yield piece
        except (socket.timeout, TimeoutError) as exc:
            raise AIProviderError("上游流式响应超时", kind="timeout") from exc
        except OSError as exc:
            raise AIProviderError(f"上游流中断: {exc}", kind="http") from exc

    return iterator()


def test_connection(config: ProviderConfig) -> dict:
    """连通性测试：最小请求。"""
    content, usage = chat_json(
        config,
        [{"role": "user", "content": '只输出 JSON：{"ping":1}'}],
        temperature=0.0,
        max_tokens=20,
    )
    return {"ok": True, "latency_hint": content[:60], "usage": usage}
