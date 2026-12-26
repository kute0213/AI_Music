"""标准 MIDI 文件导出（SMF Type-1，纯标准库）。"""

from __future__ import annotations

import math
import struct
from typing import Any

from backend.audio.drums import DRUM_MAP
from backend.audio.note import note_to_midi
from backend.audio.score import Score
from backend.audio.synth.presets import PRESETS

TICKS_PER_QUARTER = 480


def _vlq(value: int) -> bytes:
    value = max(0, int(value))
    buffer = [value & 0x7F]
    value >>= 7
    while value:
        buffer.append((value & 0x7F) | 0x80)
        value >>= 7
    return bytes(reversed(buffer))


def _chunk(tag: bytes, payload: bytes) -> bytes:
    return tag + struct.pack(">I", len(payload)) + payload


def _meta(meta_type: int, payload: bytes) -> bytes:
    return b"\xff" + bytes([meta_type]) + _vlq(len(payload)) + payload


def build_midi(score: Score) -> bytes:
    """把归一化乐谱导出为 MIDI 字节流。"""
    tempo = max(1, score.tempo)
    micros = int(60_000_000 / tempo)
    numerator, denominator = score.settings["time_signature"]
    dd = int(round(math.log2(denominator)))
    ticks_per_beat = TICKS_PER_QUARTER

    header = _chunk(
        b"MThd",
        struct.pack(">HHH", 1, len(score.tracks) + 1, TICKS_PER_QUARTER),
    )

    conductor = (
        _vlq(0)
        + _meta(0x51, micros.to_bytes(3, "big"))
        + _vlq(0)
        + _meta(0x58, bytes([int(numerator), dd, 24, 8]))
        + _vlq(0)
        + _meta(0x2F, b"")
    )
    chunks = [_chunk(b"MTrk", conductor)]

    channel = 0
    for track in score.tracks:
        is_drum = track["instrument"] == "drum_kit_standard"
        if is_drum:
            track_channel = 9
        else:
            if channel == 9:
                channel += 1
            track_channel = min(15, channel)
            channel += 1

        preset = PRESETS.get(track["instrument"], {})
        program = int(preset.get("gm_program", 0))

        events: list[tuple[int, int, bytes]] = []
        name_bytes = track["name"].encode("utf-8")[:60]
        events.append((0, 0, _meta(0x03, name_bytes)))
        events.append((0, 1, bytes([0xC0 | track_channel, max(0, min(127, program))])))

        for note in track["notes"]:
            if is_drum:
                midi = DRUM_MAP.get(note["pitch"], 38)
            else:
                midi = note_to_midi(note["pitch"])
            start_tick = int(round(float(note["start"]) * ticks_per_beat))
            end_tick = int(round((float(note["start"]) + float(note["duration"])) * ticks_per_beat))
            velocity = int(max(1, min(127, note["velocity"])))
            events.append((start_tick, 2, bytes([0x90 | track_channel, midi, velocity])))
            events.append((max(start_tick, end_tick), 1, bytes([0x80 | track_channel, midi, 0])))

        events.sort(key=lambda item: (item[0], item[1]))
        payload = bytearray()
        last_tick = 0
        for tick, _order, data in events:
            payload += _vlq(tick - last_tick) + data
            last_tick = tick
        payload += _vlq(0) + _meta(0x2F, b"")
        chunks.append(_chunk(b"MTrk", bytes(payload)))

    return header + b"".join(chunks)
