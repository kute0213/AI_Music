"""本地规则生成器：无 API Key 时的确定性作曲。"""

from __future__ import annotations

import hashlib
import json
import random
from typing import Any

from backend.ai.prompts import DEFAULT_INSTRUMENT_SET, STYLE_PRESETS
from backend.audio.drums import DRUM_KIT_ID
from backend.audio.note import midi_to_note, note_to_midi, normalize_key
from backend.audio.score import Score, empty_settings
from backend.audio.synth.presets import PRESETS

SCALES: dict[str, list[int]] = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10],
    "pentatonic": [0, 2, 4, 7, 9],
}

RHYTHMS = [
    [(0, 1.0), (1, 0.5), (1.5, 0.5), (2, 1.0), (3, 1.0)],
    [(0, 1.5), (1.5, 0.5), (2, 1.0), (3, 0.5), (3.5, 0.5)],
    [(0, 2.0), (2, 1.0), (3, 1.0)],
    [(0, 0.5), (0.5, 0.5), (1, 1.0), (2, 1.5), (3.5, 0.5)],
    [(0, 1.0), (1, 1.0), (2, 0.5), (2.5, 0.5), (3, 1.0)],
]


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def _seed(payload: dict[str, Any]) -> int:
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return int(hashlib.sha1(serialized.encode("utf-8")).hexdigest()[:8], 16)


def _degree_midi(root: int, scale: list[int], degree: int, octave: int = 0) -> int:
    size = len(scale)
    octave_shift = degree // size
    return root + scale[degree % size] + 12 * octave_shift + 12 * octave


def _find_degree(scale: list[int], semitone: int) -> int:
    mod = semitone % 12
    for index, value in enumerate(scale):
        if value == mod:
            return index
    return 0


def _track(track_id: str, instrument: str, name: str, notes: list[dict], gain: float, pan: float, send: float) -> dict:
    return {
        "id": track_id,
        "name": name,
        "instrument": instrument,
        "gain_db": gain,
        "pan": pan,
        "mute": False,
        "solo": False,
        "reverb_send": send,
        "octave_shift": 0,
        "notes": notes,
    }


def _pick_instruments(payload: dict[str, Any], style_cfg: dict[str, Any]) -> tuple[str, str, str, str | None]:
    requested = [item for item in payload.get("instruments") or [] if item in PRESETS]
    melodic = requested[0] if requested else DEFAULT_INSTRUMENT_SET[0]
    harmony = requested[1] if len(requested) > 1 else DEFAULT_INSTRUMENT_SET[1]
    bass = requested[2] if len(requested) > 2 else DEFAULT_INSTRUMENT_SET[2]
    drum = next((item for item in requested if item == DRUM_KIT_ID), None)
    if drum is None and not requested and style_cfg.get("drums"):
        drum = DRUM_KIT_ID
    if drum is None and DRUM_KIT_ID in requested:
        drum = DRUM_KIT_ID
    return melodic, harmony, bass, drum


def _melody(bars: int, root: int, scale: list[int], progression: list[int], rng: random.Random) -> list[dict]:
    notes: list[dict] = []
    for bar in range(bars):
        chord_degree = progression[bar % len(progression)]
        chord_tones = [chord_degree, chord_degree + 2, chord_degree + 4]
        pattern = RHYTHMS[2] if bar < 2 else rng.choice(RHYTHMS)
        for index, (offset, duration) in enumerate(pattern):
            if index % 2 == 0:
                degree = chord_tones[rng.randrange(len(chord_tones))]
            else:
                degree = chord_degree + rng.choice([1, 2, 3, 4, 5])
            octave = 0 if bar < bars - 2 else 0
            midi = _degree_midi(root, scale, degree, octave)
            if bar >= bars - 2 and index == len(pattern) - 1:
                duration = max(duration, 2.0)
            # 末尾长音不越过小节线，避免归一化时把 bars 撑大
            duration = min(duration, 4.0 - offset)
            velocity = 88 if bar >= 2 else 78
            if bar >= bars * 0.5:
                velocity += 8
            velocity += rng.randint(-5, 5)
            notes.append(
                {
                    "pitch": midi_to_note(_clamp(midi, 24, 100)),
                    "start": round(bar * 4 + offset, 3),
                    "duration": round(min(duration, 4.0), 3),
                    "velocity": _clamp(velocity, 40, 118),
                }
            )
    return notes


def _bass(bars: int, root: int, scale: list[int], progression: list[int], style: str, rng: random.Random) -> list[dict]:
    notes: list[dict] = []
    for bar in range(bars):
        degree = progression[bar % len(progression)]
        if style == "爵士":
            for beat in range(4):
                degree = degree + (1 if beat % 2 else 0)
                midi = _degree_midi(root, scale, degree, -2)
                notes.append(
                    {
                        "pitch": midi_to_note(_clamp(midi, 24, 60)),
                        "start": bar * 4 + beat,
                        "duration": 0.9,
                        "velocity": 84 + rng.randint(-4, 4),
                    }
                )
        else:
            root_midi = _degree_midi(root, scale, degree, -2)
            fifth_midi = _degree_midi(root, scale, degree + 4, -2)
            for beat, midi, duration in ((0, root_midi, 1.8), (2, fifth_midi if bar % 2 else root_midi, 1.8)):
                notes.append(
                    {
                        "pitch": midi_to_note(_clamp(midi, 24, 60)),
                        "start": bar * 4 + beat,
                        "duration": duration,
                        "velocity": 86 + rng.randint(-4, 4),
                    }
                )
    return notes


def _harmony(bars: int, root: int, scale: list[int], progression: list[int], rng: random.Random) -> list[dict]:
    notes: list[dict] = []
    for bar in range(bars):
        degree = progression[bar % len(progression)]
        for offset in (0, 2, 4):
            midi = _degree_midi(root, scale, degree + offset)
            notes.append(
                {
                    "pitch": midi_to_note(_clamp(midi, 36, 84)),
                    "start": bar * 4,
                    "duration": 3.8,
                    "velocity": 66 + rng.randint(-4, 4),
                }
            )
    return notes


def _drums(bars: int, rng: random.Random) -> list[dict]:
    notes: list[dict] = []
    for bar in range(bars):
        base = bar * 4
        notes.append({"pitch": "kick", "start": base, "duration": 0.25, "velocity": 108})
        notes.append({"pitch": "kick", "start": base + 2.5, "duration": 0.25, "velocity": 94})
        notes.append({"pitch": "snare", "start": base + 1, "duration": 0.25, "velocity": 102})
        notes.append({"pitch": "snare", "start": base + 3, "duration": 0.25, "velocity": 102})
        for eighth in range(8):
            notes.append(
                {
                    "pitch": "hihat_closed",
                    "start": base + eighth * 0.5,
                    "duration": 0.2,
                    "velocity": 72 + rng.randint(-6, 6),
                }
            )
        if bar % 4 == 3:
            notes.append({"pitch": "tom_high", "start": base + 3.0, "duration": 0.2, "velocity": 96})
            notes.append({"pitch": "tom_mid", "start": base + 3.5, "duration": 0.2, "velocity": 96})
        if bar == 0:
            notes.append({"pitch": "crash", "start": base, "duration": 0.5, "velocity": 88})
    return notes


def compose_locally(payload: dict[str, Any]) -> dict[str, Any]:
    """根据参数生成完整乐谱（确定性）。"""
    rng = random.Random(_seed(payload))
    style = payload.get("style") or "流行"
    style_cfg = STYLE_PRESETS.get(style, STYLE_PRESETS["流行"])
    mode = (payload.get("mode") or style_cfg.get("mode") or "major").lower()
    scale = SCALES.get(mode, SCALES["major"])
    if mode == "pentatonic" and payload.get("mode") not in SCALES:
        scale = SCALES["pentatonic"]
    key = normalize_key(payload.get("key") or "C")
    root = note_to_midi(f"{key}4")
    bars = _clamp(int(payload.get("bars") or 16), 4, 64)
    tempo = _clamp(int(payload.get("tempo") or style_cfg.get("tempo", 100)), 30, 240)
    progression = style_cfg.get("progression", [0, 4, 5, 3])

    melodic, harmony, bass, drum = _pick_instruments(payload, style_cfg)

    tracks = [
        _track("trk_1", melodic, "旋律", _melody(bars, root, scale, progression, rng), -4.0, 0.1, 0.22),
        _track("trk_2", harmony, "和声", _harmony(bars, root, scale, progression, rng), -10.0, -0.1, 0.4),
        _track("trk_3", bass, "低音", _bass(bars, root, scale, progression, style, rng), -5.0, 0.0, 0.08),
    ]
    if drum:
        tracks.append(_track("trk_4", drum, "鼓组", _drums(bars, rng), -5.0, 0.0, 0.1))

    settings = empty_settings(bars, tempo)
    settings["key"] = key
    settings["mode"] = mode if mode in SCALES else "major"
    settings["swing"] = float(style_cfg.get("swing", 0.0))

    payload_score = {
        "schema": "score/v1",
        "meta": {
            "title": (payload.get("prompt") or "本地生成乐曲")[:60],
            "author": "MonoStudio 本地引擎",
            "description": f"风格 {style}，本地规则生成",
            "created_at": "",
        },
        "settings": settings,
        "tracks": tracks,
    }
    score = Score.from_dict(payload_score)
    return score.to_dict()


def variation_locally(base_score: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """本地变奏：按强度做音高/节奏微调，保持调性与结构。"""
    data = json.loads(json.dumps(base_score))
    scope = payload.get("scope") or "melody"
    strength = float(payload.get("strength") or 0.5)
    rng = random.Random(_seed({"base": data.get("meta", {}).get("title", ""), **payload}))
    scale = SCALES.get(data["settings"].get("mode", "major"), SCALES["major"])

    for track in data.get("tracks", []):
        if track.get("instrument") == DRUM_KIT_ID:
            continue
        if scope in {"rhythm", "all"}:
            for note in track["notes"]:
                if rng.random() < strength * 0.5:
                    note["start"] = max(0.0, round(note["start"] + rng.choice([-0.5, 0.5]), 3))
        if scope in {"melody", "all"}:
            for note in track["notes"]:
                if rng.random() < strength * 0.6:
                    midi = note_to_midi(note["pitch"])
                    step = _find_degree(scale, midi % 12) + rng.choice([-1, 1])
                    new_midi = _degree_midi(midi - midi % 12, scale, step)
                    note["pitch"] = midi_to_note(max(24, min(100, new_midi)))
    data["meta"]["description"] = "本地变奏"
    return Score.from_dict(data).to_dict()


def harmonize_locally(base_score: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """本地配和声：保留原轨，追加弦乐铺底与低音。"""
    data = json.loads(json.dumps(base_score))
    rng = random.Random(_seed({"harmonize": data.get("meta", {}).get("title", "")}))
    settings = data["settings"]
    bars = int(settings.get("bars", 16))
    scale = SCALES.get(settings.get("mode", "major"), SCALES["major"])
    root = note_to_midi(f"{normalize_key(settings.get('key', 'C'))}4")
    progression = STYLE_PRESETS.get(payload.get("style") or "古典", STYLE_PRESETS["古典"])["progression"]

    existing = {track.get("instrument") for track in data.get("tracks", [])}
    if "bowed_strings_ensemble" not in existing:
        data["tracks"].append(
            _track("trk_pad", "bowed_strings_ensemble", "弦乐和声",
                   _harmony(bars, root, scale, progression, rng), -12.0, -0.15, 0.45)
        )
    if "pluck_bass_electric" not in existing:
        data["tracks"].append(
            _track("trk_bass", "pluck_bass_electric", "低音",
                   _bass(bars, root, scale, progression, "古典", rng), -6.0, 0.0, 0.08)
        )
    data["meta"]["description"] = "本地配和声"
    return Score.from_dict(data).to_dict()
