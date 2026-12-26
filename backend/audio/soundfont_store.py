"""SoundFont 音源管理：发现文件、下载/上传、Sampler 缓存。"""

from __future__ import annotations

import logging
import os
import shutil
import tarfile
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from backend.audio.sf2 import Sampler, SoundFont, SoundFontError
from backend.config.settings import settings
from backend.utils.files import dir_size

logger = logging.getLogger(__name__)

DEFAULT_DOWNLOAD = "https://raw.githubusercontent.com/craffel/pretty-midi/main/pretty_midi/TimGM6mb.sf2"
FILE_NAME = "default.sf2"
MAX_DOWNLOAD_BYTES = 400 * 1024 * 1024

_lock = threading.Lock()
_samplers: dict[tuple[str, float, int], Sampler] = {}
_download_state: dict[str, Any] = {"state": "idle", "progress": 0, "message": ""}


def soundfont_dir() -> Path:
    path = settings.data_dir / "soundfonts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def current_path() -> Path | None:
    """优先环境变量 SF2_PATH，其次 data/soundfonts/default.sf2，最后任意 .sf2。"""
    env_path = os.getenv("SF2_PATH", "").strip()
    if env_path:
        path = Path(env_path).expanduser()
        return path if path.exists() else None
    preferred = soundfont_dir() / FILE_NAME
    if preferred.exists() and preferred.stat().st_size > 1024:
        return preferred
    candidates = sorted(
        (item for item in soundfont_dir().glob("*.sf2") if item.stat().st_size > 1024),
        key=lambda item: item.stat().st_size,
        reverse=True,
    )
    return candidates[0] if candidates else None


def enabled() -> bool:
    from backend.services import settings_service

    return settings_service.get_bool("use_soundfont", True)


def get_sampler(sample_rate: int) -> Sampler | None:
    """按文件路径 + mtime 缓存 Sampler；音源缺失时返回 None。"""
    path = current_path()
    if path is None:
        return None
    try:
        stamp = path.stat().st_mtime
    except OSError:
        return None
    key = (str(path), stamp, int(sample_rate))
    with _lock:
        cached = _samplers.get(key)
        if cached is not None:
            return cached
        try:
            soundfont = SoundFont(path)
        except (SoundFontError, OSError) as exc:
            logger.warning("SoundFont 载入失败：%s", exc)
            return None
        sampler = Sampler(soundfont, sample_rate)
        _samplers.clear()
        _samplers[key] = sampler
        return sampler


def invalidate() -> None:
    with _lock:
        for sampler in _samplers.values():
            try:
                sampler.sf.close()
            except Exception:  # noqa: BLE001 - 关闭失败不影响替换
                pass
        _samplers.clear()


def status() -> dict[str, Any]:
    path = current_path()
    state = dict(_download_state)
    result: dict[str, Any] = {
        "installed": path is not None,
        "enabled": enabled(),
        "file": path.name if path else "",
        "size_mb": round(path.stat().st_size / 1024 / 1024, 1) if path else 0,
        "download": state,
    }
    if path is not None:
        sampler = get_sampler(44100)
        if sampler is not None:
            result["presets"] = len(sampler.sf.presets)
            result["samples"] = len(sampler.sf.samples)
    return result


def _set_state(state: str, progress: int, message: str = "") -> None:
    _download_state.update({"state": state, "progress": progress, "message": message})


def download_async(url: str = "") -> dict[str, Any]:
    """后台下载音源；重复调用返回当前状态。"""
    with _lock:
        if _download_state.get("state") in {"downloading", "extracting"}:
            return dict(_download_state)
        _set_state("downloading", 0, "准备下载")
    thread = threading.Thread(target=_download_worker, args=(url or DEFAULT_DOWNLOAD,), daemon=True)
    thread.start()
    return dict(_download_state)


def _download_worker(url: str) -> None:
    tmp_dir = Path(tempfile.mkdtemp(prefix="sf2-"))
    archive = tmp_dir / Path(url.split("?")[0]).name
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "MonoStudio/1.0"})
        with urllib.request.urlopen(request, timeout=120) as response, open(archive, "wb") as handle:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                handle.write(chunk)
                done += len(chunk)
                if done > MAX_DOWNLOAD_BYTES:
                    raise SoundFontError("音源文件超过 400MB 上限")
                if total:
                    _set_state("downloading", int(done * 100 / total), "下载音源中")

        _set_state("extracting", 100, "解包音源中")
        source = _extract_soundfont(archive, tmp_dir)
        if source is None:
            raise SoundFontError("压缩包中没有 .sf2 文件")
        target = soundfont_dir() / FILE_NAME
        invalidate()  # Windows 下必须先释放 mmap 才能覆盖文件
        shutil.move(str(source), target)
        _set_state("done", 100, f"已安装 {target.name}")
        logger.info("SoundFont 安装完成：%s", target)
    except Exception as exc:  # noqa: BLE001 - 下载失败要反馈给前端
        logger.warning("SoundFont 下载失败：%s", exc)
        _set_state("failed", 0, str(exc)[:200])
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _extract_soundfont(archive: Path, workdir: Path) -> Path | None:
    suffix = archive.name.lower()
    if suffix.endswith(".sf2"):
        return archive
    target = workdir / "extracted"
    target.mkdir(exist_ok=True)
    if suffix.endswith((".tar.gz", ".tgz", ".tar")):
        with tarfile.open(archive) as tar:
            for member in tar.getmembers():
                if member.isfile() and member.name.lower().endswith(".sf2"):
                    member.name = Path(member.name).name
                    tar.extract(member, target)
                    return target / member.name
        return None
    if suffix.endswith(".zip"):
        with zipfile.ZipFile(archive) as zf:
            for name in zf.namelist():
                if name.lower().endswith(".sf2"):
                    zf.extract(name, target)
                    return target / Path(name).name
        return None
    return None


def save_upload(filename: str, stream) -> Path:
    """保存用户上传的 .sf2。"""
    name = Path(filename or "").name
    if not name.lower().endswith(".sf2"):
        raise ValueError("仅支持 .sf2 文件")
    target = soundfont_dir() / FILE_NAME
    temp = target.with_suffix(".upload")
    stream.save(temp)
    if temp.stat().st_size < 4096:
        temp.unlink(missing_ok=True)
        raise ValueError("文件太小，不是有效的 SoundFont")
    invalidate()  # Windows 下必须先释放 mmap 才能覆盖文件
    temp.replace(target)
    return target


def remove() -> bool:
    invalidate()
    removed = False
    for path in soundfont_dir().glob("*.sf2"):
        path.unlink(missing_ok=True)
        removed = True
    return removed


def storage_bytes() -> int:
    return dir_size(soundfont_dir())
