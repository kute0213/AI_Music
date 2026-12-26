"""乐谱校验与归一化。"""

import pytest

from backend.audio.score import Score, ScoreValidationError, empty_score, normalize_score


def minimal_score(notes=None, bars=4, tempo=96):
    score = empty_score("测试", bars=bars, tempo=tempo)
    score["tracks"][0]["notes"] = notes or [
        {"pitch": "C4", "start": 0, "duration": 1, "velocity": 96}
    ]
    return score


def test_minimal_valid():
    score = Score.from_dict(minimal_score(), strict=True)
    assert score.tempo == 96
    assert score.duration_seconds() > 0
    assert score.note_count() == 1


def test_missing_schema_strict():
    payload = minimal_score()
    payload.pop("schema")
    with pytest.raises(ScoreValidationError):
        Score.from_dict(payload, strict=True)


def test_many_tracks_allowed():
    """轨道数量不设上限（仍受总音符数约束）。"""
    payload = minimal_score()
    template = payload["tracks"][0]
    payload["tracks"] = [
        {**template, "id": f"trk_{index + 1}", "name": f"轨 {index + 1}"} for index in range(64)
    ]
    score = Score.from_dict(payload, strict=True)
    assert len(score.tracks) == 64


def test_large_note_count_allowed():
    """音符总数不设上限。"""
    payload = minimal_score([{"pitch": "C4", "start": 0, "duration": 1, "velocity": 90}] * 20001)
    score = Score.from_dict(payload, strict=True)
    assert score.note_count() == 20001


def test_duration_calculation():
    score = Score.from_dict(minimal_score(bars=16, tempo=96))
    # 16 小节 × 4 拍 ÷ 96 BPM = 40 秒，加混响尾巴
    assert 40.0 <= score.duration_seconds() <= 44.5


def test_unknown_fields_ignored():
    payload = minimal_score()
    payload["unknown"] = {"x": 1}
    payload["tracks"][0]["weird"] = True
    score = Score.from_dict(payload, strict=True)
    assert "unknown" not in score.to_dict()


def test_note_out_of_range_folded():
    payload = minimal_score([{"pitch": "C9", "start": 0, "duration": 1, "velocity": 90}])
    score = Score.from_dict(payload)
    assert score.tracks[0]["notes"][0]["pitch"] != "C9"


def test_invalid_note_dropped():
    payload = minimal_score([{"pitch": "H9", "start": 0, "duration": 1, "velocity": 90}])
    score = Score.from_dict(payload)
    assert score.note_count() == 0


def test_bars_expand_to_cover_notes():
    payload = minimal_score([{"pitch": "C4", "start": 20, "duration": 2, "velocity": 90}], bars=2)
    data, warnings = normalize_score(payload)
    assert data["settings"]["bars"] >= 6


def test_drum_invalid_key():
    payload = minimal_score([{"pitch": "C4", "start": 0, "duration": 1, "velocity": 90}])
    payload["tracks"][0]["instrument"] = "drum_kit_standard"
    score = Score.from_dict(payload)
    assert score.note_count() == 0
