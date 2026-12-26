"""音频编码：WAV 写入、FFmpeg 转码与探测。"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
from scipy.io import wavfile

logger = logging.getLogger(__name__)

INSTALL_HINT = (
    "未检测到 FFmpeg。Windows 可在终端执行 winget install Gyan.FFmpeg，"
    "或把 ffmpeg.exe 所在目录加入 PATH；也可设置环境变量 FFMPEG_BIN 指向 ffmpeg.exe。"
    "安装后需重启本程序。当前可先导出 WAV（无需 FFmpeg）。"
)


class AudioEncodeError(RuntimeError):
    """编码失败。"""


def _resolve_tool(name: str) -> str | None:
    """解析可执行文件：环境变量 > PATH > Windows 常见安装位置。"""
    env_value = os.getenv(f"{name.upper()}_BIN", "").strip()
    if env_value and Path(env_value).exists():
        return env_value

    found = shutil.which(name)
    if found:
        return found

    if os.name == "nt":
        exe = f"{name}.exe"
        candidates = [
            Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "ffmpeg" / "bin" / exe,
            Path("C:/ffmpeg") / "bin" / exe,
            Path.home() / "ffmpeg" / "bin" / exe,
        ]
        for path in candidates:
            if path.exists():
                return str(path)
    return None


def ffmpeg_available() -> bool:
    return _resolve_tool("ffmpeg") is not None


def ffmpeg_version() -> str:
    tool = _resolve_tool("ffmpeg")
    if not tool:
        return "missing"
    try:
        result = subprocess.run(
            [tool, "-version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        first = (result.stdout or "").splitlines()[0]
        return first.split(" version ")[-1].split(" ")[0] if " version " in first else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def write_wav(path: Path, audio: np.ndarray, sample_rate: int) -> None:
    """float32 [-1,1] → 16bit PCM WAV。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(audio, -1.0, 1.0)
    if clipped.ndim == 2 and clipped.shape[1] == 2:
        pcm = (clipped * 32767.0).astype("<i2")
        wavfile.write(str(path), sample_rate, pcm)
    else:
        pcm = (clipped * 32767.0).astype("<i2")
        wavfile.write(str(path), sample_rate, pcm)
    logger.debug("WAV 写入 %s (%s bytes)", path, path.stat().st_size)


def transcode(source: Path, target: Path, fmt: str) -> None:
    """WAV → MP3/OGG（FFmpeg 子进程）。"""
    if fmt == "wav":
        if source != target:
            shutil.copyfile(source, target)
        return
    tool = _resolve_tool("ffmpeg")
    if not tool:
        raise AudioEncodeError(INSTALL_HINT)
    if fmt == "mp3":
        codec = ["-codec:a", "libmp3lame", "-b:a", "192k"]
    elif fmt == "ogg":
        codec = ["-codec:a", "libvorbis", "-q:a", "5"]
    else:
        raise AudioEncodeError(f"不支持的格式: {fmt}")

    target.parent.mkdir(parents=True, exist_ok=True)
    command = [
        tool, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(source), *codec, "-ar", "44100", str(target),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=180, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AudioEncodeError(f"FFmpeg 调用失败: {exc}") from exc
    if result.returncode != 0 or not target.exists():
        raise AudioEncodeError((result.stderr or "FFmpeg 编码失败").strip()[:300])


def probe_duration(path: Path) -> float:
    """用 ffprobe 读取时长，失败返回 0。"""
    tool = _resolve_tool("ffprobe")
    if not tool or not path.exists():
        return 0.0
    try:
        result = subprocess.run(
            [
                tool, "-v", "error", "-show_entries", "format=duration",
                "-of", "default=nw=1:nk=1", str(path),
            ],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        return float((result.stdout or "0").strip() or 0.0)
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0.0


def encode(audio: np.ndarray, sample_rate: int, target: Path, fmt: str) -> int:
    """写 WAV（需要时）并转码，返回文件大小。"""
    wav_path = target.with_suffix(".wav")
    write_wav(wav_path, audio, sample_rate)
    if fmt == "wav":
        if wav_path != target:
            wav_path.replace(target)
    else:
        try:
            transcode(wav_path, target, fmt)
        except AudioEncodeError:
            wav_path.unlink(missing_ok=True)
            raise
        wav_path.unlink(missing_ok=True)
    return target.stat().st_size if target.exists() else 0
