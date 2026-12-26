"""本地规则生成器。"""

from backend.ai import fallback
from backend.audio.note import note_to_midi
from backend.audio.score import Score, beats_per_bar


PARAMS = {
    "prompt": "轻快的夏日清晨，钢琴与弦乐",
    "style": "流行",
    "key": "C",
    "mode": "major",
    "tempo": 104,
    "bars": 16,
    "instruments": ["keys_piano_grand", "bowed_strings_ensemble", "pluck_bass_electric"],
}


def test_deterministic():
    first = fallback.compose_locally(PARAMS)
    second = fallback.compose_locally(PARAMS)
    assert first == second


def test_structure():
    score = Score.from_dict(fallback.compose_locally(PARAMS), strict=True)
    assert len(score.tracks) >= 3
    assert score.note_count() >= 32
    assert score.settings["bars"] == 16


def test_notes_in_range():
    score = Score.from_dict(fallback.compose_locally(PARAMS))
    for track in score.tracks:
        if track["instrument"] == "drum_kit_standard":
            continue
        for note in track["notes"]:
            assert 0 <= note_to_midi(note["pitch"]) <= 127


def test_time_within_bars():
    score = Score.from_dict(fallback.compose_locally(PARAMS))
    limit = score.settings["bars"] * beats_per_bar(score.settings) + 0.01
    for track in score.tracks:
        for note in track["notes"]:
            assert note["start"] + note["duration"] <= limit


def test_pentatonic_style():
    params = dict(PARAMS, style="国风", mode="pentatonic", bars=8)
    score = Score.from_dict(fallback.compose_locally(params))
    allowed = {0, 2, 4, 7, 9}
    melody = score.tracks[0]["notes"]
    assert melody
    for note in melody:
        assert note_to_midi(note["pitch"]) % 12 in allowed


def test_variation_keeps_tempo_and_bars():
    base = fallback.compose_locally(PARAMS)
    changed = fallback.variation_locally(base, {"scope": "melody", "strength": 0.5})
    assert changed["settings"]["tempo"] == base["settings"]["tempo"]
    assert changed["settings"]["bars"] == base["settings"]["bars"]


def test_harmonize_adds_tracks():
    base = fallback.compose_locally(PARAMS)
    before = len(base["tracks"])
    changed = fallback.harmonize_locally(base, {"style": "古典"})
    assert len(changed["tracks"]) >= before
