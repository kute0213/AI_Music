"""文本工具：截断、密钥掩码、下载文件名。"""

from __future__ import annotations

import re
import unicodedata


def truncate(text: str, limit: int = 200) -> str:
    if not text:
        return ""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def mask_secret(value: str) -> str:
    """密钥掩码：只保留末 4 位。"""
    if not value:
        return ""
    if len(value) <= 4:
        return "*" * len(value)
    return "****" + value[-4:]


def safe_download_name(title: str, stamp: str, ext: str) -> str:
    """生成 ASCII 安全的下载文件名（中文由 filename* 承载）。"""
    base = re.sub(r"[^0-9A-Za-z_-]+", "_", unicodedata.normalize("NFKD", title)).strip("_")
    base = base[:40] or "monostudio"
    return f"{base}_{stamp}.{ext}"


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()
