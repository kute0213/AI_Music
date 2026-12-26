"""MIDI 导入（backend/audio/midi_reader.py）往返转换。"""

from backend.audio.midi_reader import build_score, parse_midi_bytes
from backend.audio.midi_writer import build_midi
from backend.audio.score import Score, empty_score


def sample_score():
    payload = empty_score("往返测试", bars=4)
    payload["settings"]["tempo"] = 150
    payload["tracks"][0]["notes"] = [
        {"pitch": "C4", "start": 0, "duration": 1, "velocity": 96},
        {"pitch": "E4", "start": 1, "duration": 1, "velocity": 88},
    ]
    payload["tracks"].append(
        {
            "id": "trk_2",
            "name": "鼓组",
            "instrument": "drum_kit_standard",
            "gain_db": -4,
            "pan": 0,
            "reverb_send": 0.1,
            "notes": [
                {"pitch": "kick", "start": 0, "duration": 0.25, "velocity": 110},
                {"pitch": "snare", "start": 1, "duration": 0.25, "velocity": 100},
            ],
        }
    )
    return Score.from_dict(payload)


def test_roundtrip():
    score = sample_score()
    parsed = parse_midi_bytes(build_midi(score))
    assert parsed["tempo"] == int(60_000_000 / 150)
    assert parsed["time_signature"] == (4, 4)

    converted = Score.from_dict(build_score(parsed, "往返测试"), strict=True)
    assert converted.tempo == 150
    # MIDI 不记录小节数，按实际内容长度推算（2 拍 = 1 小节）
    assert converted.settings["bars"] == 1
    assert [len(track["notes"]) for track in converted.tracks] == [2, 2]
    assert converted.tracks[0]["notes"][0]["pitch"] == "C4"
    assert converted.tracks[1]["instrument"] == "drum_kit_standard"
    assert {note["pitch"] for note in converted.tracks[1]["notes"]} == {"kick", "snare"}
