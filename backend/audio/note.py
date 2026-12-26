"""音名、MIDI 与频率换算。"""

from __future__ import annotations

import re

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_FLAT_TO_SHARP = {
    "Cb": "B", "Db": "C#", "Eb": "D#", "Fb": "E", "Gb": "F#",
    "Ab": "G#", "Bb": "A#",
}
_NOTE_RE = re.compile(r"^([A-Ga-g])([#b]?)(-?\d{1,2})$")
_SEMITONE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

MIN_MIDI = 0
MAX_MIDI = 127


class NoteError(ValueError):
    """音名非法。"""


def note_to_midi(value: str | int) -> int:
    """把音名或 MIDI 数字转成 MIDI 编号（C4=60）。"""
    if isinstance(value, bool):
        raise NoteError(f"非法音高: {value!r}")
    if isinstance(value, int):
        if not MIN_MIDI <= value <= MAX_MIDI:
            raise NoteError(f"MIDI 超出范围: {value}")
        return value
    if not isinstance(value, str):
        raise NoteError(f"非法音高: {value!r}")
    text = value.strip().replace("♯", "#").replace("♭", "b")
    match = _NOTE_RE.match(text)
    if not match:
        raise NoteError(f"非法音名: {value}")
    letter, accidental, octave_text = match.groups()
    semitone = _SEMITONE[letter.upper()]
    if accidental == "#":
        semitone += 1
    elif accidental == "b":
        semitone -= 1
    midi = (int(octave_text) + 1) * 12 + semitone
    if not MIN_MIDI <= midi <= MAX_MIDI:
        raise NoteError(f"音高超出范围: {value}")
    return midi


def midi_to_note(midi: int) -> str:
    midi = int(midi)
    if not MIN_MIDI <= midi <= MAX_MIDI:
        raise NoteError(f"MIDI 超出范围: {midi}")
    octave = midi // 12 - 1
    return f"{NOTE_NAMES[midi % 12]}{octave}"


def normalize_note_name(value: str | int) -> str:
    """归一为升号音名（Db4 → C#4）。"""
    return midi_to_note(note_to_midi(value))


def note_to_freq(value: str | int) -> float:
    midi = note_to_midi(value)
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def midi_to_freq(midi: float) -> float:
    return 440.0 * (2.0 ** ((float(midi) - 69) / 12.0))


def normalize_key(key: str) -> str:
    """调名归一为升号（如 Db → C#）。"""
    if not key:
        return "C"
    text = key.strip().replace("♯", "#").replace("♭", "b")
    if not text:
        return "C"
    letter = text[0].upper()
    accidental = text[1:] if len(text) > 1 else ""
    if accidental == "b" and f"{letter}b" in _FLAT_TO_SHARP:
        return _FLAT_TO_SHARP[f"{letter}b"]
    if accidental == "#":
        return f"{letter}#"
    if letter in "ABCDEFG":
        return letter
    return "C"


def shift_midi(midi: int, semitones: int) -> int:
    return max(MIN_MIDI, min(MAX_MIDI, midi + semitones))


def fold_into_range(midi: int, low: int, high: int) -> int:
    """把音高按八度折叠到音域内；无法折叠则夹到边界。"""
    value = midi
    while value < low and value + 12 <= high + 12:
        value += 12
    while value > high and value - 12 >= low - 12:
        value -= 12
    return max(low, min(high, value))
