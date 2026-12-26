"""乐器服务：列表、详情、试听缓存。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.audio import instruments as instrument_registry
from backend.audio.drums import DRUM_MAP, drum_kit_payload
from backend.audio.instruments import list_instruments
from backend.audio.renderer import render_instrument_preview
from backend.config.settings import settings
from backend.core.errors import ApiError
from backend.db.repositories import setting_repo
from backend.utils.files import sha1_text


def states() -> dict[str, dict[str, Any]]:
    return setting_repo.list_instrument_states()


def list_all(family: str = "", q: str = "", enabled_only: bool = False) -> list[dict[str, Any]]:
    return list_instruments(states(), family=family, q=q, enabled_only=enabled_only)


def detail(instrument_id: str) -> dict[str, Any]:
    item = instrument_registry.get_instrument(instrument_id, states())
    if not item:
        raise ApiError(40401, "乐器不存在")
    return item


def families() -> list[dict[str, Any]]:
    return instrument_registry.family_counts(states())


def enabled_ids() -> set[str]:
    return {key for key, row in states().items() if int(row.get("enabled", 1))}


def require_enabled(instrument_id: str) -> None:
    item = instrument_registry.get_instrument(instrument_id, states())
    if not item:
        raise ApiError(40401, f"乐器 {instrument_id} 不存在")
    if not item["enabled"]:
        raise ApiError(40901, f"乐器「{item['name']}」已被禁用")


def preview_wav(instrument_id: str, pitch: str, duration: float, velocity: int) -> Path:
    item = detail(instrument_id)
    if not item["enabled"]:
        raise ApiError(40901, f"乐器「{item['name']}」已被禁用")
    if instrument_id == "drum_kit_standard":
        if pitch not in DRUM_MAP:
            raise ApiError(40003, "鼓组试听需使用鼓件键名", details={"field": "note"})
    else:
        from backend.audio.note import NoteError, note_to_midi

        try:
            midi = note_to_midi(pitch)
            low = note_to_midi(item["range"]["low"])
            high = note_to_midi(item["range"]["high"])
        except (NoteError, TypeError, KeyError) as exc:
            raise ApiError(40003, "音高不合法", details={"field": "note"}) from exc
        if not low <= midi <= high:
            raise ApiError(40003, f"该乐器音域为 {item['range']['low']} - {item['range']['high']}",
                           details={"field": "note"})

    duration = max(0.2, min(4.0, float(duration)))
    cache_key = sha1_text(f"{instrument_id}:{pitch}:{duration}:{velocity}:v1")
    cache_path = settings.tmp_dir / f"preview_{cache_key}.wav"
    if cache_path.exists():
        return cache_path

    from backend.audio.encoder import write_wav

    audio = render_instrument_preview(instrument_id, pitch, duration, velocity)
    write_wav(cache_path, audio, 44100)
    return cache_path


def drum_kit() -> list[dict[str, Any]]:
    return drum_kit_payload()
