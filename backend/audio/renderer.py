"""渲染编排：乐谱校验 → 合成 → 音频数组。"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, Callable

import numpy as np

from backend.audio.score import Score, ScoreValidationError, normalize_score
from backend.audio.synth import dsp, voices
from backend.audio.synth.engine import SynthEngine
from backend.audio.synth.presets import PRESETS

logger = logging.getLogger(__name__)


def parse_score(payload: Any, *, strict: bool = False) -> Score:
    try:
        return Score.from_dict(payload, strict=strict)
    except ScoreValidationError:
        raise
    except ValueError as exc:
        raise ScoreValidationError([str(exc)]) from exc


def score_fingerprint(payload: Any) -> str:
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(serialized.encode("utf-8")).hexdigest()


def render_score(
    payload: Any,
    *,
    sample_rate: int = 44100,
    with_metronome: bool = False,
    progress_cb: Callable[[int], None] | None = None,
    strict: bool = False,
) -> tuple[np.ndarray, Score]:
    """把乐谱渲染为立体声 float32。"""
    score = parse_score(payload, strict=strict)
    engine = SynthEngine(score, sample_rate=sample_rate, with_metronome=with_metronome)
    audio = engine.render(progress_cb)
    if progress_cb:
        progress_cb(100)
    logger.info(
        "渲染完成: 时长 %.2fs, 采样 %s, 峰值 %.3f",
        score.duration_seconds(),
        len(audio),
        float(np.max(np.abs(audio))) if audio.size else 0.0,
    )
    return audio, score


def render_instrument_preview(
    instrument_id: str,
    pitch: str,
    duration: float = 2.0,
    velocity: int = 96,
    sample_rate: int = 44100,
) -> np.ndarray:
    """单音试听：返回立体声。"""
    preset = PRESETS.get(instrument_id)
    if preset is None:
        raise KeyError(instrument_id)
    duration = float(max(0.2, min(4.0, duration)))
    seed = int(hashlib.sha1(f"{instrument_id}:{pitch}".encode("utf-8")).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    wave = voices.render_note(preset, pitch, duration, velocity, sample_rate, rng)
    wave = dsp.smooth_edges(wave, sample_rate, 5.0)
    peak = float(np.max(np.abs(wave))) if wave.size else 0.0
    if peak > 1e-6:
        wave = wave / peak * dsp.db_to_gain(-3.0)
    stereo = np.repeat(wave[:, None], 2, axis=1).astype(np.float32)
    return stereo
