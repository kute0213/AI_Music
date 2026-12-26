"""MIDI 导出格式。"""

from backend.audio.midi_writer import TICKS_PER_QUARTER, build_midi
from backend.audio.score import Score, empty_score


def sample_score():
    payload = empty_score("MIDI 测试", bars=4)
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


def test_header():
    data = build_midi(sample_score())
    assert data[:4] == b"MThd"
    assert data[8] == 0  # format 1 (big-endian uint16 high byte)
    header_length = int.from_bytes(data[4:8], "big")
    assert header_length == 6
    division = int.from_bytes(data[12:14], "big")
    assert division == TICKS_PER_QUARTER


def test_track_count():
    data = build_midi(sample_score())
    tracks = int.from_bytes(data[10:12], "big")
    assert tracks == 3  # 指挥轨 + 2 条乐器轨
    assert data.count(b"MTrk") == 3


def test_note_on_count():
    data = build_midi(sample_score())
    assert data.count(b"\x90") >= 2


def test_drum_mapping():
    data = build_midi(sample_score())
    # 通道 9 的 note_on 字节为 0x99
    assert b"\x99" in data


def test_conductor_track_has_delta_time():
    """指挥轨每个事件前必须有 delta-time，否则外部软件读不到速度。"""
    score = sample_score()
    data = build_midi(score)
    chunk = data[data.index(b"MTrk") + 8 :]
    assert chunk[:1] == b"\x00"
    assert chunk[1] == 0xFF and chunk[2] == 0x51
    assert int.from_bytes(chunk[4:7], "big") == int(60_000_000 / score.tempo)

