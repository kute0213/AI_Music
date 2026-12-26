"""录音服务：上传校验、落盘与元数据。"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any

from backend.audio import encoder
from backend.config.settings import settings
from backend.core.errors import ApiError
from backend.db.repositories import recording_repo
from backend.services import settings_service
from backend.utils.files import AUDIO_EXTS, ext_of, remove_quietly, sniff_audio

logger = logging.getLogger(__name__)

MIME_BY_EXT = {
    "webm": "audio/webm",
    "ogg": "audio/ogg",
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "aac": "audio/aac",
    "mp4": "audio/mp4",
}


def _payload(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "original_name": row["original_name"],
        "mime": row["mime"],
        "size_bytes": row["size_bytes"],
        "duration_sec": round(float(row.get("duration_sec") or 0), 2),
        "created_at": row["created_at"],
        "stream_url": f"/api/v1/recordings/{row['id']}/stream",
        "download_url": f"/api/v1/recordings/{row['id']}/stream?download=1",
    }


def upload(
    user: dict[str, Any],
    file_storage,
    title: str = "",
    duration_sec: float = 0.0,
) -> dict[str, Any]:
    if file_storage is None or not file_storage.filename:
        raise ApiError(40003, "请选择要上传的音频文件", details={"field": "file"})

    original_name = Path(file_storage.filename).name
    ext = ext_of(original_name)
    if ext not in AUDIO_EXTS:
        raise ApiError(40005, "仅支持 webm/ogg/wav/mp3/m4a 音频")

    limit = settings_service.max_upload_bytes()
    head = file_storage.stream.read(64)
    detected = sniff_audio(head)
    if detected is None:
        raise ApiError(40005, "文件内容不是可识别的音频格式")
    file_storage.stream.seek(0)

    rec_id = uuid.uuid4().hex
    file_name = f"{rec_id}.{ext}"
    target = settings.recordings_dir / file_name
    size = 0
    try:
        with open(target, "wb") as handle:
            while True:
                chunk = file_storage.stream.read(1024 * 256)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise ApiError(40006, f"文件超过 {limit // (1024 * 1024)}MB 上限")
                handle.write(chunk)
    except ApiError:
        remove_quietly(target)
        raise
    except OSError as exc:
        remove_quietly(target)
        raise ApiError(50000, "文件保存失败") from exc

    if size == 0:
        remove_quietly(target)
        raise ApiError(40005, "文件为空")

    probed = encoder.probe_duration(target)
    final_duration = probed or float(duration_sec or 0.0)
    recording_repo.create(
        rec_id=rec_id,
        user_id=user["id"],
        title=(title or Path(original_name).stem or "录音")[:80],
        original_name=original_name[:120],
        file_name=file_name,
        mime=MIME_BY_EXT.get(ext, file_storage.mimetype or "application/octet-stream"),
        size_bytes=size,
        duration_sec=round(final_duration, 2),
    )
    return _payload(recording_repo.get(rec_id))


def list_recordings(user: dict[str, Any], page: int, size: int) -> dict[str, Any]:
    rows, total = recording_repo.list_by_user(user["id"], page=page, size=size)
    return {
        "items": [_payload(row) for row in rows],
        "page": page,
        "size": size,
        "total": total,
        "pages": (total + size - 1) // size,
    }


def _owned(user: dict[str, Any], rec_id: str) -> dict[str, Any]:
    row = recording_repo.get(rec_id)
    if not row:
        raise ApiError(40401, "录音不存在")
    if row["user_id"] != user["id"] and user["role"] != "admin":
        raise ApiError(40301, "无权访问该录音")
    return row


def detail(user: dict[str, Any], rec_id: str) -> dict[str, Any]:
    return _payload(_owned(user, rec_id))


def rename(user: dict[str, Any], rec_id: str, title: str) -> dict[str, Any]:
    _owned(user, rec_id)
    name = (title or "").strip()[:80]
    if not name:
        raise ApiError(40003, "标题不能为空", details={"field": "title"})
    recording_repo.rename(rec_id, name)
    return _payload(recording_repo.get(rec_id))


def delete(user: dict[str, Any], rec_id: str) -> None:
    row = _owned(user, rec_id)
    remove_quietly(settings.recordings_dir / row["file_name"])
    recording_repo.delete(rec_id)


def stream_path(user: dict[str, Any], rec_id: str) -> tuple[Path, str, str]:
    row = _owned(user, rec_id)
    path = settings.recordings_dir / row["file_name"]
    if not path.exists():
        raise ApiError(40401, "录音文件已丢失")
    return path, row["mime"], row["title"]
