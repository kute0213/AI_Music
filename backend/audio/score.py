"""乐谱模型：score/v1 校验、归一化与时长计算。"""

from __future__ import annotations

import math
from typing import Any

from backend.audio.drums import DRUM_KIT_ID, DRUM_MAP
from backend.audio.note import (
    NoteError,
    fold_into_range,
    midi_to_note,
    normalize_key,
    note_to_midi,
)
from backend.audio.synth.presets import PRESETS

SCHEMA = "score/v1"

MAX_BARS = 128
MIN_TEMPO = 30
MAX_TEMPO = 240
ALLOWED_TIME_SIGNATURES = {(4, 4), (3, 4), (6, 8), (2, 4)}
ALLOWED_MODES = {"major", "minor", "dorian", "mixolydian", "pentatonic"}
DEFAULT_INSTRUMENT = "keys_piano_grand"
MAX_DURATION_SECONDS = 480.0
# 轨道级释音参数：松开琴键后的余音长度 / 踩下延音踏板后的余音长度（秒）
MIN_RELEASE = 0.02
MIN_PEDAL_RELEASE = 0.2
MAX_RELEASE = 6.0


class ScoreValidationError(ValueError):
    """乐谱结构非法，携带错误列表。"""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("；".join(errors) if errors else "乐谱结构非法")


def _clamp(value: float, low: float, high: float) -> float:
    return float(max(low, min(high, value)))


def _as_float(value: Any, default: float) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(result) or math.isinf(result):
        return default
    return result


def _as_int(value: Any, default: int) -> int:
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def beats_per_bar(settings: dict) -> float:
    signature = settings.get("time_signature") or [4, 4]
    numerator, denominator = int(signature[0]), int(signature[1])
    return numerator * 4.0 / denominator


def empty_settings(bars: int = 16, tempo: int = 96) -> dict[str, Any]:
    return {
        "tempo": tempo,
        "time_signature": [4, 4],
        "key": "C",
        "mode": "major",
        "bars": bars,
        "swing": 0.0,
        "master_gain_db": 0.0,
        "reverb": {"enabled": True, "mix": 0.18, "decay": 2.4, "predelay_ms": 20},
        "eq": {"low_db": 0.0, "mid_db": 0.0, "high_db": 0.0},
        "metronome": False,
    }


def empty_score(title: str = "未命名乐曲", bars: int = 16, tempo: int = 96) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "meta": {"title": title, "author": "", "description": "", "created_at": ""},
        "settings": empty_settings(bars, tempo),
        "tracks": [
            {
                "id": "trk_1",
                "name": PRESETS[DEFAULT_INSTRUMENT]["name"],
                "instrument": DEFAULT_INSTRUMENT,
                "gain_db": -3.0,
                "pan": 0.0,
                "mute": False,
                "solo": False,
                "reverb_send": 0.2,
                "octave_shift": 0,
                "release": PRESETS[DEFAULT_INSTRUMENT]["params"]["release"],
                "pedal": False,
                "pedal_release": PRESETS[DEFAULT_INSTRUMENT]["pedal"]["release"],
                "notes": [],
            }
        ],
    }


def collect_errors(payload: Any) -> list[str]:
    """结构性问题检查（用于 AI 输出反馈，不修改数据）。"""
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["顶层必须是 JSON 对象"]
    if payload.get("schema") != SCHEMA:
        errors.append(f"schema 必须为 {SCHEMA}")
    settings = payload.get("settings")
    if not isinstance(settings, dict):
        errors.append("缺少 settings 对象")
        settings = {}
    tempo = settings.get("tempo")
    if not isinstance(tempo, (int, float)) or not MIN_TEMPO <= tempo <= MAX_TEMPO:
        errors.append(f"settings.tempo 必须是 {MIN_TEMPO}-{MAX_TEMPO} 的数字")
    signature = settings.get("time_signature")
    if not (
        isinstance(signature, list)
        and len(signature) == 2
        and (int(signature[0]), int(signature[1])) in ALLOWED_TIME_SIGNATURES
    ):
        errors.append("settings.time_signature 必须是 [4,4]/[3,4]/[6,8]/[2,4] 之一")
    bars = settings.get("bars")
    if not isinstance(bars, (int, float)) or not 1 <= bars <= MAX_BARS:
        errors.append(f"settings.bars 必须是 1-{MAX_BARS} 的数字")

    tracks = payload.get("tracks")
    if not isinstance(tracks, list) or not tracks:
        errors.append("tracks 必须是非空数组")
        return errors

    for index, track in enumerate(tracks):
        label = f"tracks[{index}]"
        if not isinstance(track, dict):
            errors.append(f"{label} 必须是对象")
            continue
        instrument = track.get("instrument")
        if instrument not in PRESETS:
            errors.append(f"{label}.instrument '{instrument}' 不存在")
        release = track.get("release")
        if release is not None and (
            not isinstance(release, (int, float)) or not MIN_RELEASE <= release <= MAX_RELEASE
        ):
            errors.append(f"{label}.release 必须在 {MIN_RELEASE}-{MAX_RELEASE} 秒之间")
        pedal = track.get("pedal")
        if pedal is not None and not isinstance(pedal, bool):
            errors.append(f"{label}.pedal 必须是布尔值")
        pedal_release = track.get("pedal_release")
        if pedal_release is not None and (
            not isinstance(pedal_release, (int, float)) or not MIN_PEDAL_RELEASE <= pedal_release <= MAX_RELEASE
        ):
            errors.append(f"{label}.pedal_release 必须在 {MIN_PEDAL_RELEASE}-{MAX_RELEASE} 秒之间")
        notes = track.get("notes")
        if not isinstance(notes, list):
            errors.append(f"{label}.notes 必须是数组")
            continue
        is_drum = instrument == DRUM_KIT_ID
        for note_index, note in enumerate(notes[:50]):
            note_label = f"{label}.notes[{note_index}]"
            if not isinstance(note, dict):
                errors.append(f"{note_label} 必须是对象")
                continue
            pitch = note.get("pitch")
            if is_drum:
                if pitch not in DRUM_MAP:
                    errors.append(f"{note_label}.pitch 必须是鼓件键名")
            else:
                try:
                    note_to_midi(pitch)
                except (NoteError, TypeError):
                    errors.append(f"{note_label}.pitch 非法: {pitch!r}")
            start = note.get("start")
            if not isinstance(start, (int, float)) or start < 0:
                errors.append(f"{note_label}.start 必须是非负数字")
            duration = note.get("duration")
            if not isinstance(duration, (int, float)) or not 0.05 <= duration <= 64:
                errors.append(f"{note_label}.duration 必须在 0.05-64 拍之间")
            velocity = note.get("velocity", 96)
            if not isinstance(velocity, (int, float)) or not 1 <= velocity <= 127:
                errors.append(f"{note_label}.velocity 必须在 1-127 之间")

    return errors


def normalize_score(payload: Any, *, strict: bool = False) -> tuple[dict[str, Any], list[str]]:
    """归一化乐谱：补齐缺失字段、夹紧越界值、丢弃非法音符。"""
    if not isinstance(payload, dict):
        raise ScoreValidationError(["乐谱必须是 JSON 对象"])

    if strict:
        errors = collect_errors(payload)
        if errors:
            raise ScoreValidationError(errors)

    warnings: list[str] = []
    raw_settings = payload.get("settings") if isinstance(payload.get("settings"), dict) else {}
    settings = empty_settings()

    settings["tempo"] = int(_clamp(_as_int(raw_settings.get("tempo"), 96), MIN_TEMPO, MAX_TEMPO))
    signature = raw_settings.get("time_signature")
    if (
        isinstance(signature, list)
        and len(signature) == 2
        and (int(signature[0]), int(signature[1])) in ALLOWED_TIME_SIGNATURES
    ):
        settings["time_signature"] = [int(signature[0]), int(signature[1])]
    elif signature is not None:
        warnings.append("拍号非法，已改为 4/4")

    settings["key"] = normalize_key(str(raw_settings.get("key") or "C"))
    mode = str(raw_settings.get("mode") or "major").lower()
    settings["mode"] = mode if mode in ALLOWED_MODES else "major"
    settings["bars"] = int(_clamp(_as_int(raw_settings.get("bars"), 16), 1, MAX_BARS))
    settings["swing"] = round(_clamp(_as_float(raw_settings.get("swing"), 0.0), 0.0, 0.5), 3)
    settings["master_gain_db"] = round(
        _clamp(_as_float(raw_settings.get("master_gain_db"), 0.0), -12.0, 6.0), 1
    )

    reverb = raw_settings.get("reverb") if isinstance(raw_settings.get("reverb"), dict) else {}
    settings["reverb"] = {
        "enabled": bool(reverb.get("enabled", True)),
        "mix": round(_clamp(_as_float(reverb.get("mix"), 0.18), 0.0, 1.0), 2),
        "decay": round(_clamp(_as_float(reverb.get("decay"), 2.4), 0.3, 8.0), 2),
        "predelay_ms": int(_clamp(_as_int(reverb.get("predelay_ms"), 20), 0, 200)),
    }
    eq = raw_settings.get("eq") if isinstance(raw_settings.get("eq"), dict) else {}
    settings["eq"] = {
        "low_db": round(_clamp(_as_float(eq.get("low_db"), 0.0), -9.0, 9.0), 1),
        "mid_db": round(_clamp(_as_float(eq.get("mid_db"), 0.0), -9.0, 9.0), 1),
        "high_db": round(_clamp(_as_float(eq.get("high_db"), 0.0), -9.0, 9.0), 1),
    }
    settings["metronome"] = bool(raw_settings.get("metronome", False))

    raw_tracks = payload.get("tracks") if isinstance(payload.get("tracks"), list) else []
    if not raw_tracks:
        warnings.append("乐谱没有轨道，已补一条钢琴轨")
        raw_tracks = [{"instrument": DEFAULT_INSTRUMENT, "notes": []}]

    bpb = beats_per_bar(settings)
    used_ids: set[str] = set()
    tracks: list[dict[str, Any]] = []

    for index, raw_track in enumerate(raw_tracks):
        if not isinstance(raw_track, dict):
            warnings.append(f"第 {index + 1} 条轨道非法，已跳过")
            continue
        instrument = str(raw_track.get("instrument") or DEFAULT_INSTRUMENT)
        if instrument not in PRESETS:
            warnings.append(f"乐器 {instrument} 不存在，已替换为三角钢琴")
            instrument = DEFAULT_INSTRUMENT
        preset = PRESETS[instrument]
        is_drum = instrument == DRUM_KIT_ID

        track_id = str(raw_track.get("id") or f"trk_{index + 1}")
        while track_id in used_ids:
            track_id = f"{track_id}_{index}"
        used_ids.add(track_id)

        min_midi = note_to_midi(preset["low"])
        max_midi = note_to_midi(preset["high"])
        octave_shift = int(_clamp(_as_int(raw_track.get("octave_shift"), 0), -2, 2))

        notes: list[dict[str, Any]] = []
        raw_notes = raw_track.get("notes") if isinstance(raw_track.get("notes"), list) else []
        for raw_note in raw_notes:
            if not isinstance(raw_note, dict):
                continue
            try:
                velocity = int(_clamp(_as_int(raw_note.get("velocity"), 96), 1, 127))
                start = round(_clamp(_as_float(raw_note.get("start"), 0.0), 0.0, 1e6), 6)
                duration = round(_clamp(_as_float(raw_note.get("duration"), 1.0), 0.05, 64.0), 6)
                pitch_value = raw_note.get("pitch")
                if is_drum:
                    pitch = str(pitch_value)
                    if pitch not in DRUM_MAP:
                        warnings.append(f"鼓件 {pitch!r} 非法，已忽略")
                        continue
                else:
                    midi = note_to_midi(pitch_value)
                    midi += octave_shift * 12
                    folded = fold_into_range(midi, min_midi, max_midi)
                    if folded != midi:
                        warnings.append("存在超出音域的音符，已折叠八度")
                    pitch = midi_to_note(folded)
            except (NoteError, TypeError, ValueError):
                warnings.append(f"非法音符已忽略: {raw_note!r}")
                continue
            notes.append(
                {
                    "pitch": pitch,
                    "start": start,
                    "duration": duration,
                    "velocity": velocity,
                }
            )

        notes.sort(key=lambda item: (item["start"], item["pitch"]))
        pedal_info = preset.get("pedal", {"supported": False, "release": 3.0})
        release = _clamp(
            _as_float(raw_track.get("release"), preset["params"]["release"]),
            MIN_RELEASE,
            MAX_RELEASE,
        )
        pedal = bool(raw_track.get("pedal", False)) and bool(pedal_info["supported"])
        if raw_track.get("pedal") and not pedal_info["supported"]:
            warnings.append(f"乐器「{preset['name']}」没有延音踏板，已忽略踏板设置")
        pedal_release = _clamp(
            _as_float(raw_track.get("pedal_release"), pedal_info["release"]),
            MIN_PEDAL_RELEASE,
            MAX_RELEASE,
        )
        tracks.append(
            {
                "id": track_id,
                "name": str(raw_track.get("name") or preset["name"])[:40],
                "instrument": instrument,
                "gain_db": round(
                    _clamp(_as_float(raw_track.get("gain_db"), preset["params"]["gain_db"]), -24.0, 6.0), 1
                ),
                "pan": round(_clamp(_as_float(raw_track.get("pan"), preset["params"].get("pan", 0.0)), -1.0, 1.0), 2),
                "mute": bool(raw_track.get("mute", False)),
                "solo": bool(raw_track.get("solo", False)),
                "reverb_send": round(
                    _clamp(_as_float(raw_track.get("reverb_send"), 0.2), 0.0, 1.0), 2
                ),
                "octave_shift": octave_shift,
                "release": round(release, 2),
                "pedal": pedal,
                "pedal_release": round(pedal_release, 2),
                "notes": notes,
            }
        )

    if not tracks:
        tracks = empty_score()["tracks"]

    # 保证小节覆盖所有音符
    last_end = 0.0
    for track in tracks:
        for note in track["notes"]:
            last_end = max(last_end, note["start"] + note["duration"])
    required_bars = int(math.ceil(last_end / bpb)) if bpb else settings["bars"]
    if required_bars > settings["bars"]:
        settings["bars"] = min(MAX_BARS, required_bars)
        if last_end > MAX_BARS * bpb:
            warnings.append("乐曲超过 128 小节，超出部分已裁掉")
    limit = settings["bars"] * bpb
    for track in tracks:
        clipped = []
        for note in track["notes"]:
            if note["start"] >= limit:
                continue
            note["duration"] = min(note["duration"], max(0.05, limit - note["start"]))
            clipped.append(note)
        track["notes"] = clipped

    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    result = {
        "schema": SCHEMA,
        "meta": {
            "title": str(meta.get("title") or "未命名乐曲")[:80],
            "author": str(meta.get("author") or "")[:40],
            "description": str(meta.get("description") or "")[:200],
            "created_at": str(meta.get("created_at") or ""),
        },
        "settings": settings,
        "tracks": tracks,
    }
    # 去重 warnings 保持顺序
    deduped = list(dict.fromkeys(warnings))
    return result, deduped


class Score:
    """已归一化的乐谱对象。"""

    def __init__(self, data: dict[str, Any], warnings: list[str] | None = None) -> None:
        self.data = data
        self.warnings = warnings or []

    @classmethod
    def from_dict(cls, payload: Any, *, strict: bool = False) -> "Score":
        data, warnings = normalize_score(payload, strict=strict)
        return cls(data, warnings)

    def to_dict(self) -> dict[str, Any]:
        return self.data

    @property
    def settings(self) -> dict[str, Any]:
        return self.data["settings"]

    @property
    def tracks(self) -> list[dict[str, Any]]:
        return self.data["tracks"]

    @property
    def tempo(self) -> int:
        return int(self.settings["tempo"])

    @property
    def bars(self) -> int:
        return int(self.settings["bars"])

    @property
    def beats_per_bar(self) -> float:
        return beats_per_bar(self.settings)

    def instrument_ids(self) -> list[str]:
        return list(dict.fromkeys(track["instrument"] for track in self.tracks))

    def note_count(self) -> int:
        return sum(len(track["notes"]) for track in self.tracks)

    def last_beat(self) -> float:
        end = 0.0
        for track in self.tracks:
            for note in track["notes"]:
                end = max(end, float(note["start"]) + float(note["duration"]))
        return end

    def total_beats(self) -> float:
        return max(self.bars * self.beats_per_bar, self.last_beat())

    def duration_seconds(self, include_tail: bool = True) -> float:
        seconds = self.total_beats() * 60.0 / max(1, self.tempo)
        if include_tail and self.settings.get("reverb", {}).get("enabled", True):
            seconds += min(4.0, float(self.settings["reverb"].get("decay", 2.4)))
        return round(seconds, 3)

    def active_tracks(self) -> list[dict[str, Any]]:
        solo = [track for track in self.tracks if track.get("solo")]
        if solo:
            return [track for track in solo if not track.get("mute")]
        return [track for track in self.tracks if not track.get("mute")]
