"""文件工具：安全路径、命名、大小、魔数嗅探、清理。"""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from pathlib import Path

from backend.config.settings import settings

SAFE_NAME_RE = re.compile(r"^[a-f0-9]{32}\.[a-z0-9]{2,5}$")
AUDIO_EXTS = {"webm", "ogg", "wav", "mp3", "m4a", "aac", "mp4"}
RENDER_EXTS = {"wav", "mp3", "ogg"}

_KIND_DIRS = {
    "renders": settings.renders_dir,
    "recordings": settings.recordings_dir,
    "uploads": settings.uploads_dir,
    "tmp": settings.tmp_dir,
}


def kind_dir(kind: str) -> Path:
    path = _KIND_DIRS.get(kind)
    if path is None:
        raise ValueError(f"未知文件类别: {kind}")
    path.mkdir(parents=True, exist_ok=True)
    return path


def is_safe_name(name: str) -> bool:
    return bool(SAFE_NAME_RE.match(name or ""))


def safe_path(kind: str, name: str) -> Path | None:
    """只允许 UUID.ext 形式的文件名，杜绝路径穿越。"""
    if not is_safe_name(name):
        return None
    return kind_dir(kind) / name


def new_file_name(ext: str) -> str:
    clean = re.sub(r"[^a-z0-9]", "", ext.lower())
    return f"{uuid.uuid4().hex}.{clean}"


def sha1_bytes(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def sha1_text(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def remove_quietly(path: Path | str | None) -> None:
    if not path:
        return
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass


def dir_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                continue
    return total


def file_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def sniff_audio(head: bytes) -> str | None:
    """根据文件头返回容器类型，无法识别返回 None。"""
    if not head:
        return None
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head[:4] == b"OggS":
        return "ogg"
    if head[:4] == b"fLaC":
        return "flac"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    if head[:4] == b"ID3" or (len(head) > 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
        return "mp3"
    if head[4:8] == b"ftyp":
        return "m4a"
    return None


def ext_of(filename: str) -> str:
    return Path(filename or "").suffix.lower().lstrip(".")


def format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"
