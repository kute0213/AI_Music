"""混音引擎：结尾必须留有释音尾巴。"""

import numpy as np

from backend.audio.score import Score, empty_score
from backend.audio.synth.engine import SynthEngine


def tail_score(reverb: bool) -> Score:
    payload = empty_score("尾音测试", bars=1)
    payload["settings"]["tempo"] = 120
    payload["settings"]["reverb"] = {"enabled": reverb, "mix": 0.2, "decay": 2.0}
    payload["tracks"][0]["notes"] = [
        {"pitch": "C4", "start": 3.5, "duration": 0.5, "velocity": 96},
    ]
    return Score.from_dict(payload)


def test_render_keeps_release_tail_without_reverb():
    """关闭混响时也要留出释音时间，不能把最后一个音切断。"""
    score = tail_score(reverb=False)
    audio = SynthEngine(score).render()
    content_seconds = 2.0  # 4 拍 @120BPM
    assert len(audio) / 44100 > content_seconds + 0.25
    tail = audio[int((content_seconds + 0.05) * 44100) :]
    assert float(np.max(np.abs(tail))) > 1e-3


def test_render_length_includes_reverb_decay():
    score = tail_score(reverb=True)
    audio = SynthEngine(score).render()
    assert len(audio) / 44100 > 2.0 + 0.25 + 2.0
