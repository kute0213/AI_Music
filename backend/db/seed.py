"""种子数据：管理员、默认设置、乐器状态、示例模板。"""

from __future__ import annotations

import json
import logging

from backend.audio.instruments import list_instruments
from backend.audio.score import Score, empty_settings
from backend.core.security import LOCAL_USERNAME
from backend.db.repositories import project_repo, setting_repo, user_repo
from backend.utils.timeutil import utc_now_iso

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS: dict[str, tuple[str, int]] = {
    "ai_provider": ("none", 0),
    "ai_base_url": ("", 0),
    "ai_model": ("", 0),
    "ai_api_key": ("", 1),
    "ai_timeout_sec": ("90", 0),
    "ai_auto_fallback": ("1", 0),
    "use_soundfont": ("1", 0),
    "max_upload_mb": ("50", 0),
    "max_render_seconds": ("480", 0),
}


def seed_all() -> None:
    ensure_local_user()
    setting_repo.ensure_defaults(DEFAULT_SETTINGS)
    sync_instruments()
    ensure_templates()


def ensure_local_user() -> None:
    """自部署单用户：无登录、无密码，仅作为本地数据归属。"""
    if user_repo.get_by_username(LOCAL_USERNAME):
        return
    user_repo.create(
        username=LOCAL_USERNAME,
        display_name="本地用户",
        email="3846415473@qq.com",
    )
    logger.info("已创建本地用户 %s（无需登录）", LOCAL_USERNAME)



def sync_instruments() -> None:
    for index, instrument in enumerate(list_instruments()):
        setting_repo.ensure_instrument(instrument["id"], index)


def _track(track_id: str, instrument: str, name: str, notes: list[dict], gain: float = -6.0,
           pan: float = 0.0, reverb: float = 0.2) -> dict:
    return {
        "id": track_id,
        "name": name,
        "instrument": instrument,
        "gain_db": gain,
        "pan": pan,
        "mute": False,
        "solo": False,
        "reverb_send": reverb,
        "octave_shift": 0,
        "notes": notes,
    }


def _template_piano_etude() -> dict:
    melody_pitches = ["C4", "E4", "G4", "E4", "A4", "G4", "E4", "D4"]
    melody = []
    for bar in range(8):
        for step in range(4):
            pitch = melody_pitches[(step + bar) % len(melody_pitches)]
            melody.append({"pitch": pitch, "start": bar * 4 + step, "duration": 0.9, "velocity": 92})
    chords = ["C3", "A2", "F2", "G2"]
    left = []
    for bar in range(8):
        root = chords[bar % 4]
        for offset, duration in ((0, 1.8), (2, 1.8)):
            left.append({"pitch": root, "start": bar * 4 + offset, "duration": duration, "velocity": 72})
    return {
        "schema": "score/v1",
        "meta": {"title": "钢琴练习曲（C 大调）", "author": "示例", "description": "8 小节示范模板", "created_at": utc_now_iso()},
        "settings": empty_settings(8, 92),
        "tracks": [
            _track("trk_1", "keys_piano_grand", "右手旋律", melody, -4.0, 0.1, 0.22),
            _track("trk_2", "keys_piano_grand", "左手伴奏", left, -7.0, -0.1, 0.2),
        ],
    }


def _template_strings_pad() -> dict:
    chord_roots = ["C3", "G2", "A2", "F2"]
    pad = []
    for bar in range(16):
        root = chord_roots[bar % 4]
        pad.append({"pitch": root, "start": bar * 4, "duration": 3.8, "velocity": 70})
    melody_pitches = ["E5", "G5", "A5", "G5", "E5", "D5", "C5", "D5"]
    melody = []
    for bar in range(16):
        pitch = melody_pitches[bar % len(melody_pitches)]
        melody.append({"pitch": pitch, "start": bar * 4, "duration": 2.0, "velocity": 84})
        melody.append({"pitch": melody_pitches[(bar + 2) % len(melody_pitches)], "start": bar * 4 + 2, "duration": 1.6, "velocity": 76})
    return {
        "schema": "score/v1",
        "meta": {"title": "弦乐铺底与钢琴", "author": "示例", "description": "16 小节铺底模板", "created_at": utc_now_iso()},
        "settings": empty_settings(16, 78),
        "tracks": [
            _track("trk_1", "bowed_strings_ensemble", "弦乐铺底", pad, -11.0, 0.0, 0.4),
            _track("trk_2", "keys_piano_grand", "钢琴旋律", melody, -6.0, 0.15, 0.24),
        ],
    }


def _template_drum_groove() -> dict:
    drums = []
    for bar in range(8):
        base = bar * 4
        drums.append({"pitch": "kick", "start": base, "duration": 0.25, "velocity": 110})
        drums.append({"pitch": "kick", "start": base + 2.5, "duration": 0.25, "velocity": 96})
        drums.append({"pitch": "snare", "start": base + 1, "duration": 0.25, "velocity": 104})
        drums.append({"pitch": "snare", "start": base + 3, "duration": 0.25, "velocity": 104})
        for eighth in range(8):
            drums.append({"pitch": "hihat_closed", "start": base + eighth * 0.5, "duration": 0.2, "velocity": 78})
    bass = []
    roots = ["E2", "E2", "C2", "D2"]
    for bar in range(8):
        root = roots[bar % 4]
        for beat in range(4):
            bass.append({"pitch": root, "start": bar * 4 + beat, "duration": 0.8, "velocity": 88})
    return {
        "schema": "score/v1",
        "meta": {"title": "鼓组与贝斯律动", "author": "示例", "description": "8 小节节奏模板", "created_at": utc_now_iso()},
        "settings": empty_settings(8, 100),
        "tracks": [
            _track("trk_1", "drum_kit_standard", "鼓组", drums, -4.0, 0.0, 0.1),
            _track("trk_2", "pluck_bass_electric", "贝斯", bass, -5.0, 0.0, 0.06),
        ],
    }


def ensure_templates() -> None:
    if project_repo.list_templates():
        return
    admin = user_repo.get_by_username(LOCAL_USERNAME)
    if not admin:
        return
    for builder in (_template_piano_etude, _template_strings_pad, _template_drum_groove):
        payload = builder()
        score = Score.from_dict(payload, strict=True)
        project_repo.create(
            user_id=admin["id"],
            title=score.data["meta"]["title"],
            score_json=json.dumps(score.to_dict(), ensure_ascii=False),
            tempo=score.tempo,
            bars=score.bars,
            track_count=len(score.tracks),
            duration_sec=score.duration_seconds(),
            instrument_ids=score.instrument_ids(),
            is_template=1,
            description=score.data["meta"]["description"],
        )
    logger.info("已写入示例模板曲")
