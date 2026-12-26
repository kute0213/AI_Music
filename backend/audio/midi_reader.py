"""标准 MIDI 文件解析与 score/v1 转换（纯标准库）。

供项目导入与 scripts/midi_to_score.py 共用：
parse_midi() 把 .mid 字节流拆成音符事件，build_score() 再转成本软件乐谱。
"""

from __future__ import annotations

import struct
from typing import Any

from backend.audio.drums import DRUM_MAP
from backend.audio.synth.presets import PRESETS

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
DRUM_KIT = "drum_kit_standard"
REVERSE_DRUMS = {value: key for key, value in DRUM_MAP.items()}
PROGRAM_TO_INSTRUMENT: dict[int, str] = {}
for _instrument_id, _preset in PRESETS.items():
    if _preset.get("engine") == "drum":
        continue
    PROGRAM_TO_INSTRUMENT.setdefault(int(_preset.get("gm_program", 0)), _instrument_id)


def midi_to_name(number: int) -> str:
    number = max(0, min(127, int(number)))
    return f"{NOTE_NAMES[number % 12]}{number // 12 - 1}"


def read_varint(data: bytes, position: int) -> tuple[int, int]:
    value = 0
    while True:
        byte = data[position]
        position += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, position


def parse_midi_bytes(data: bytes) -> dict[str, Any]:
    if data[:4] != b"MThd":
        raise ValueError("不是合法的 MIDI 文件")
    header_length = struct.unpack_from(">I", data, 4)[0]
    _format, track_count, division = struct.unpack_from(">HHH", data, 8)
    if division & 0x8000:
        raise ValueError("不支持 SMPTE 时间格式的 MIDI")
    position = 8 + header_length

    tempo = 500000
    time_signature = (4, 4)
    tracks: list[dict[str, Any]] = []
    tempo_changes = 0

    for index in range(track_count):
        if data[position : position + 4] != b"MTrk":
            break
        length = struct.unpack_from(">I", data, position + 4)[0]
        chunk = data[position + 8 : position + 8 + length]
        position += 8 + length

        tick = 0
        running = 0
        cursor = 0
        events: list[dict[str, Any]] = []
        name = ""
        programs: dict[int, int] = {}
        active: dict[tuple[int, int], list[tuple[int, int]]] = {}

        while cursor < len(chunk):
            delta, cursor = read_varint(chunk, cursor)
            tick += delta
            if cursor >= len(chunk):
                break
            status = chunk[cursor]
            if status < 0x80:
                status = running
            else:
                cursor += 1
                if status < 0xF0:
                    running = status
            kind = status & 0xF0
            channel = status & 0x0F

            if status == 0xFF:
                meta_type = chunk[cursor]
                cursor += 1
                size, cursor = read_varint(chunk, cursor)
                payload = chunk[cursor : cursor + size]
                cursor += size
                if meta_type == 0x03 and not name:
                    name = payload.decode("utf-8", errors="replace").strip()
                elif meta_type == 0x51 and size == 3:
                    tempo_changes += 1
                    if tempo_changes == 1:
                        tempo = (payload[0] << 16) | (payload[1] << 8) | payload[2]
                elif meta_type == 0x58 and size >= 2:
                    numerator = payload[0] or 4
                    denominator = 2**payload[1] if payload[1] < 8 else 4
                    time_signature = (numerator, denominator)
                elif meta_type == 0x2F:
                    break
                continue
            if status in (0xF0, 0xF7):
                size, cursor = read_varint(chunk, cursor)
                cursor += size
                continue
            if kind in (0xC0, 0xD0):
                value = chunk[cursor]
                cursor += 1
                if kind == 0xC0:
                    programs[channel] = value
                continue
            if kind in (0x80, 0x90, 0xA0, 0xB0, 0xE0):
                first = chunk[cursor]
                second = chunk[cursor + 1]
                cursor += 2
                if kind == 0x90 and second > 0:
                    active.setdefault((channel, first), []).append((tick, second))
                elif kind == 0x80 or (kind == 0x90 and second == 0):
                    stack = active.get((channel, first))
                    if stack:
                        start, velocity = stack.pop(0)
                        events.append(
                            {
                                "channel": channel,
                                "program": programs.get(channel, 0),
                                "pitch": first,
                                "start": start,
                                "end": tick,
                                "velocity": velocity,
                            }
                        )
                continue

        for (channel, pitch), stack in active.items():
            for start, velocity in stack:
                events.append(
                    {
                        "channel": channel,
                        "program": programs.get(channel, 0),
                        "pitch": pitch,
                        "start": start,
                        "end": max(start + division // 8, tick),
                        "velocity": velocity,
                    }
                )
        tracks.append({"index": index, "name": name, "events": events})

    return {
        "division": division,
        "tempo": tempo,
        "time_signature": time_signature,
        "tracks": tracks,
        "tempo_changes": tempo_changes,
    }


def build_score(parsed: dict[str, Any], title: str, quantize: float = 0.0) -> dict[str, Any]:
    division = parsed["division"]
    bpm = int(round(60_000_000 / parsed["tempo"]))
    bpm = max(30, min(240, bpm))
    beats_per_bar = parsed["time_signature"][0] or 4

    def to_beats(ticks: int) -> float:
        value = ticks / division
        if quantize > 0:
            value = round(value / quantize) * quantize
        return round(value, 4)

    score_tracks = []
    max_end = 0.0
    for track in parsed["tracks"]:
        by_channel: dict[int, list] = {}
        for event in track["events"]:
            by_channel.setdefault(event["channel"], []).append(event)
        for channel, events in sorted(by_channel.items()):
            drums = channel == 9
            notes = []
            for event in events:
                start = to_beats(event["start"])
                end = max(start + 0.05, to_beats(event["end"]))
                if drums:
                    pitch = REVERSE_DRUMS.get(event["pitch"], "snare")
                    end = start + 0.25
                else:
                    pitch = midi_to_name(event["pitch"])
                notes.append(
                    {
                        "pitch": pitch,
                        "start": start,
                        "duration": round(end - start, 4),
                        "velocity": max(1, min(127, int(event["velocity"]))),
                    }
                )
                max_end = max(max_end, end)
            if not notes:
                continue
            if drums:
                instrument = DRUM_KIT
                name = "鼓组"
                program = 0
            else:
                program = events[0].get("program", 0)
                instrument = PROGRAM_TO_INSTRUMENT.get(program, "keys_piano_grand")
                name = PRESETS[instrument]["name"]
            track_name = " / ".join(part for part in (track["name"], name) if part)
            score_tracks.append(
                {
                    "id": f"trk_m{track['index']}_{channel}",
                    "name": track_name[:40],
                    "instrument": instrument,
                    "gain_db": -3.0,
                    "pan": 0.0,
                    "reverb_send": 0.2,
                    "notes": notes,
                }
            )

    if not score_tracks:
        raise ValueError("MIDI 中没有可用的音符")

    bars = max(1, min(128, int(-(-max_end // beats_per_bar))))
    return {
        "schema": "score/v1",
        "meta": {
            "title": title[:80],
            "author": "",
            "description": (
                f"由 MIDI 转换：{len(score_tracks)} 轨 / "
                f"{sum(len(t['notes']) for t in score_tracks)} 音符"
            ),
            "created_at": "",
        },
        "settings": {
            "tempo": bpm,
            "time_signature": list(parsed["time_signature"]),
            "key": "C",
            "mode": "major",
            "bars": bars,
            "swing": 0.0,
            "reverb": {"enabled": True, "mix": 0.2, "decay": 2.0},
        },
        "tracks": score_tracks,
    }


def midi_to_score(data: bytes, title: str, quantize: float = 0.0) -> dict[str, Any]:
    """一步到位：.mid 字节流 → score/v1 字典。"""
    return build_score(parse_midi_bytes(data), title, quantize)
