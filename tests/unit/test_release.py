"""轨道级释音与延音踏板（脚踩板）。"""

import numpy as np

from backend.audio.score import Score, empty_score
from backend.audio.synth import voices
from backend.audio.synth.engine import SynthEngine
from backend.audio.synth.presets import PRESETS


def piano_score(**track_extra) -> Score:
    payload = empty_score("释音测试", bars=1)
    payload["settings"]["tempo"] = 120
    payload["settings"]["reverb"] = {"enabled": False, "mix": 0.0, "decay": 0.5}
    payload["tracks"][0]["notes"] = [{"pitch": "C4", "start": 0, "duration": 0.25, "velocity": 96}]
    payload["tracks"][0].update(track_extra)
    return Score.from_dict(payload)


def test_default_release_comes_from_preset():
    track = piano_score().tracks[0]
    assert track["release"] == PRESETS["keys_piano_grand"]["params"]["release"]
    assert track["pedal"] is False
    assert track["pedal_release"] == PRESETS["keys_piano_grand"]["pedal"]["release"]


def test_release_override_extends_wave():
    preset = PRESETS["keys_piano_grand"]
    rng = np.random.default_rng(3)
    short = voices.render_note(preset, "C4", 0.25, 96, 44100, rng, release=0.2)
    long = voices.render_note(preset, "C4", 0.25, 96, 44100, rng, release=2.0)
    assert len(long) - len(short) > 1.5 * 44100


def test_pedal_uses_pedal_release():
    """踩下延音踏板后余音按 pedal_release 走，比不踩踏板长。"""
    dry = piano_score(release=0.3, pedal=False)
    pedal = piano_score(release=0.3, pedal=True, pedal_release=3.0)
    dry_audio = SynthEngine(dry).render()
    pedal_audio = SynthEngine(pedal).render()
    assert len(pedal_audio) > len(dry_audio)
    content = 2.0  # 4 拍 @120BPM
    start = int((content + 0.5) * 44100)
    pedal_tail = pedal_audio[start:]
    assert float(np.max(np.abs(pedal_tail))) > 1e-3
    dry_tail = dry_audio[start:] if len(dry_audio) > start else np.zeros((1, 2), dtype=np.float32)
    assert float(np.max(np.abs(dry_tail))) < 1e-3


def test_pedal_ignored_without_support():
    """没有踏板的乐器强行开启会被归一化关闭并给出提示。"""
    score = piano_score()
    payload = score.to_dict()
    payload["tracks"][0]["instrument"] = "wood_flute"
    payload["tracks"][0]["pedal"] = True
    normalized = Score.from_dict(payload)
    assert normalized.tracks[0]["pedal"] is False


def test_strict_rejects_bad_release():
    payload = piano_score().to_dict()
    payload["tracks"][0]["release"] = 20
    try:
        Score.from_dict(payload, strict=True)
    except Exception as exc:  # ScoreValidationError
        assert "release" in str(exc)
    else:
        raise AssertionError("非法 release 应当被拒绝")
