"""节拍器轨。"""

from __future__ import annotations

import numpy as np

from backend.audio.score import Score


def metronome_track(score: Score, sr: int) -> np.ndarray:
    total = max(int(sr * 0.5), int(score.duration_seconds(include_tail=True) * sr))
    out = np.zeros((total, 2), dtype=np.float32)
    samples_per_beat = sr * 60.0 / max(1, score.tempo)
    beats = int(min(score.total_beats(), total / samples_per_beat)) + 1
    click_len = int(0.03 * sr)
    t = np.arange(click_len, dtype=np.float32) / sr

    for beat in range(beats):
        freq = 1500.0 if beat % int(score.beats_per_bar) == 0 else 1000.0
        env = np.exp(-t / 0.006).astype(np.float32)
        click = (np.sin(2.0 * np.pi * freq * t) * env * 0.13).astype(np.float32)
        start = int(beat * samples_per_beat)
        end = min(total, start + click_len)
        if end <= start:
            continue
        out[start:end, 0] += click[: end - start]
        out[start:end, 1] += click[: end - start]
    return out
