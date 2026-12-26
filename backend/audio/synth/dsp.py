"""通用 DSP 原语：包络、滤波器、混响、限幅、归一化。"""

from __future__ import annotations

import numpy as np
from scipy.signal import lfilter

SR_DEFAULT = 44100


def db_to_gain(db: float) -> float:
    return float(10.0 ** (db / 20.0))


def t_axis(n: int, sr: int) -> np.ndarray:
    return np.arange(n, dtype=np.float32) / float(sr)


def adsr_envelope(
    n_note: int,
    n_release: int,
    sr: int,
    attack: float,
    decay: float,
    sustain: float,
) -> np.ndarray:
    """生成 ADSR 包络，长度 = 音符长度 + 释放段。

    衰减段按完整的 decay 时间推进（不强行在音符结束处压到 sustain），
    这样长衰减音色（钢琴、拨弦）即使音符很短，也会带着自然余音进入释放段。
    """
    n_note = max(1, int(n_note))
    n_release = max(0, int(n_release))
    total = n_note + n_release
    sustain = float(max(0.0, min(1.0, sustain)))
    env = np.full(total, sustain, dtype=np.float32)

    attack_n = int(max(3, min(n_note, attack * sr)))
    if attack_n > 1:
        env[:attack_n] = np.linspace(0.0, 1.0, attack_n, endpoint=False, dtype=np.float32)

    decay_total = max(0.0, decay * sr)
    if decay_total > 1:
        span = int(min(total - attack_n, decay_total))
        if span > 1:
            progress = np.arange(span, dtype=np.float32) / decay_total
            env[attack_n : attack_n + span] = 1.0 + (sustain - 1.0) * progress

    if n_release > 0:
        env[n_note:] = np.linspace(float(env[n_note - 1]), 0.0, n_release, dtype=np.float32)
    else:
        env[-1] = 0.0

    return np.clip(env, 0.0, 1.0)


def smooth_edges(x: np.ndarray, sr: int, ms: float = 5.0) -> np.ndarray:
    """首尾淡入淡出，杜绝爆音。"""
    n = len(x)
    ramp = int(min(n // 2, max(4, sr * ms / 1000.0)))
    if ramp <= 1:
        return x
    x[:ramp] *= np.linspace(0.0, 1.0, ramp, dtype=np.float32)
    x[-ramp:] *= np.linspace(1.0, 0.0, ramp, dtype=np.float32)
    return x


def sine(freq: float | np.ndarray, n: int, sr: int, phase: float = 0.0) -> np.ndarray:
    t = t_axis(n, sr)
    if np.isscalar(freq):
        return np.sin(2.0 * np.pi * float(freq) * t + phase).astype(np.float32)
    return np.sin(2.0 * np.pi * np.cumsum(freq) / sr + phase).astype(np.float32)


def saw(freq: float, n: int, sr: int, phase: float = 0.0) -> np.ndarray:
    t = t_axis(n, sr)
    values = freq * t + phase / (2.0 * np.pi)
    return (2.0 * (values - np.floor(values + 0.5))).astype(np.float32)


def bandlimited_saw(freq, n: int, sr: int, phase: float = 0.0) -> np.ndarray:
    """polyBLEP 抗混叠锯齿波。

    freq 可以是标量或逐采样瞬时频率数组（用于颤音/滑音）。
    朴素锯齿在 44.1kHz 下会产生大量混叠，听感发"电"，这里统一改用带限波形。
    """
    n = int(n)
    if n <= 0:
        return np.zeros(0, dtype=np.float32)
    if np.isscalar(freq):
        freq_arr = np.full(n, float(freq), dtype=np.float64)
    else:
        freq_arr = np.asarray(freq, dtype=np.float64)[:n]
        if freq_arr.size < n:
            freq_arr = np.pad(freq_arr, (0, n - freq_arr.size), mode="edge")
    step = np.clip(freq_arr / float(sr), 1e-6, 0.45)
    ph = (float(phase) + np.cumsum(step)) % 1.0
    wave = 2.0 * ph - 1.0

    rising = ph < step
    x = ph[rising] / step[rising]
    wave[rising] -= x + x - x * x - 1.0

    falling = ph > 1.0 - step
    y = (ph[falling] - 1.0) / step[falling]
    wave[falling] -= y * y + y + y + 1.0
    return wave.astype(np.float32)


def square(freq: float, n: int, sr: int, phase: float = 0.0, duty: float = 0.5) -> np.ndarray:
    t = t_axis(n, sr)
    values = (freq * t + phase / (2.0 * np.pi)) % 1.0
    return np.where(values < duty, 1.0, -1.0).astype(np.float32)


def triangle(freq: float, n: int, sr: int) -> np.ndarray:
    t = t_axis(n, sr)
    values = (freq * t) % 1.0
    return (4.0 * np.abs(values - 0.5) - 1.0).astype(np.float32)


def make_noise(n: int, rng: np.random.Generator) -> np.ndarray:
    return rng.standard_normal(n).astype(np.float32)


def _normalize_coeffs(b: np.ndarray, a: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if a[0] != 1.0:
        b = b / a[0]
        a = a / a[0]
    return b, a


def biquad(kind: str, freq: float, sr: int, q: float = 0.707, gain_db: float = 0.0):
    """RBJ 双二阶滤波器系数。"""
    freq = float(max(20.0, min(freq, sr * 0.45)))
    w0 = 2.0 * np.pi * freq / sr
    cos_w0 = np.cos(w0)
    sin_w0 = np.sin(w0)
    alpha = sin_w0 / (2.0 * max(0.1, q))
    a_gain = 10.0 ** (gain_db / 40.0)
    sqrt_a = np.sqrt(a_gain)

    if kind == "lowpass":
        b = np.array([(1 - cos_w0) / 2, 1 - cos_w0, (1 - cos_w0) / 2])
        a = np.array([1 + alpha, -2 * cos_w0, 1 - alpha])
    elif kind == "highpass":
        b = np.array([(1 + cos_w0) / 2, -(1 + cos_w0), (1 + cos_w0) / 2])
        a = np.array([1 + alpha, -2 * cos_w0, 1 - alpha])
    elif kind == "bandpass":
        b = np.array([alpha, 0.0, -alpha])
        a = np.array([1 + alpha, -2 * cos_w0, 1 - alpha])
    elif kind == "peaking":
        b = np.array([1 + alpha * a_gain, -2 * cos_w0, 1 - alpha * a_gain])
        a = np.array([1 + alpha / a_gain, -2 * cos_w0, 1 - alpha / a_gain])
    elif kind == "lowshelf":
        b = a_gain * np.array([
            (a_gain + 1) - (a_gain - 1) * cos_w0 + 2 * sqrt_a * alpha,
            2 * ((a_gain - 1) - (a_gain + 1) * cos_w0),
            (a_gain + 1) - (a_gain - 1) * cos_w0 - 2 * sqrt_a * alpha,
        ])
        a = np.array([
            (a_gain + 1) + (a_gain - 1) * cos_w0 + 2 * sqrt_a * alpha,
            -2 * ((a_gain - 1) + (a_gain + 1) * cos_w0),
            (a_gain + 1) + (a_gain - 1) * cos_w0 - 2 * sqrt_a * alpha,
        ])
    elif kind == "highshelf":
        b = a_gain * np.array([
            (a_gain + 1) + (a_gain - 1) * cos_w0 + 2 * sqrt_a * alpha,
            -2 * ((a_gain - 1) + (a_gain + 1) * cos_w0),
            (a_gain + 1) + (a_gain - 1) * cos_w0 - 2 * sqrt_a * alpha,
        ])
        a = np.array([
            (a_gain + 1) - (a_gain - 1) * cos_w0 + 2 * sqrt_a * alpha,
            2 * ((a_gain - 1) - (a_gain + 1) * cos_w0),
            (a_gain + 1) - (a_gain - 1) * cos_w0 - 2 * sqrt_a * alpha,
        ])
    else:
        raise ValueError(f"未知滤波器类型: {kind}")

    return _normalize_coeffs(b, a)


def apply_filter(x: np.ndarray, b: np.ndarray, a: np.ndarray) -> np.ndarray:
    if len(x) == 0:
        return x
    return lfilter(b, a, x).astype(np.float32)


def lowpass(x: np.ndarray, freq: float, sr: int, q: float = 0.707) -> np.ndarray:
    return apply_filter(x, *biquad("lowpass", freq, sr, q))


def highpass(x: np.ndarray, freq: float, sr: int, q: float = 0.707) -> np.ndarray:
    return apply_filter(x, *biquad("highpass", freq, sr, q))


def bandpass(x: np.ndarray, freq: float, sr: int, q: float = 1.2) -> np.ndarray:
    return apply_filter(x, *biquad("bandpass", freq, sr, q))


def time_varying_lowpass(
    x: np.ndarray,
    sr: int,
    cutoff_start: float,
    cutoff_end: float,
    tau: float,
    q: float = 0.9,
    block: int = 512,
) -> np.ndarray:
    """分块重算系数的时变低通（用于滤波包络）。"""
    if len(x) == 0:
        return x
    out = np.empty_like(x)
    zi = np.zeros(2, dtype=np.float64)
    total_blocks = (len(x) + block - 1) // block
    for index in range(total_blocks):
        start = index * block
        end = min(len(x), start + block)
        t = start / sr
        ratio = float(np.exp(-t / max(1e-3, tau)))
        cutoff = cutoff_end + (cutoff_start - cutoff_end) * ratio
        b, a = biquad("lowpass", cutoff, sr, q)
        segment, zi = lfilter(b, a, x[start:end], zi=zi)
        out[start:end] = segment.astype(np.float32)
    return out


def reverb_ir(decay: float, sr: int, rng: np.random.Generator, channels: int = 2) -> np.ndarray:
    """合成混响脉冲响应：带高频阻尼的噪声尾 + 早期反射，能量归一化。

    朴素"白噪 × 指数衰减"的高频过亮、能量巨大，会让整首曲子听起来像电子空间混响；
    这里给尾部加低通阻尼并做能量归一化，使 `mix` 表示真实的干湿比例。
    """
    length = max(1, int(decay * sr))
    t = np.arange(length, dtype=np.float64) / sr
    envelope = np.exp(-6.9 * t / max(0.2, decay))
    damp_b, damp_a = biquad("lowpass", 5000.0, sr, 0.6)
    ir = np.zeros((length, channels), dtype=np.float32)
    for channel in range(channels):
        noise = rng.standard_normal(length)
        dark = lfilter(damp_b, damp_a, noise)
        ir[:, channel] = ((noise * 0.35 + dark * 0.9) * envelope).astype(np.float32)

    # 早期反射：左右微错位，制造自然空间宽度
    offsets = ((0.009, 0.5), (0.015, 0.36), (0.023, 0.27), (0.033, 0.19), (0.045, 0.12))
    for channel in range(channels):
        for delay, gain in offsets:
            index = int(delay * sr) + channel * int(0.0013 * sr)
            if index < length:
                ir[index, channel] += gain * (1.0 if channel == 0 else 0.9)

    fade = int(0.006 * sr)
    if 0 < fade < length:
        ir[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)[:, None]

    energy = np.sqrt(np.sum(ir.astype(np.float64) ** 2, axis=0))
    return (ir / np.maximum(energy, 1e-6).astype(np.float32)).astype(np.float32)


def convolve_stereo(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    """FFT 卷积混响（立体声）。"""
    from scipy.signal import fftconvolve

    out = np.zeros_like(x)
    for channel in range(min(x.shape[1], ir.shape[1])):
        wet = fftconvolve(x[:, channel], ir[:, channel], mode="full")[: len(x)]
        out[:, channel] = wet.astype(np.float32)
    return out


def soft_limit(x: np.ndarray, drive: float = 1.2) -> np.ndarray:
    return (np.tanh(x * drive) / np.tanh(drive)).astype(np.float32)


def normalize_peak(x: np.ndarray, target_db: float = -1.0) -> np.ndarray:
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    if peak < 1e-6:
        return x
    target = db_to_gain(target_db)
    return (x * (target / peak)).astype(np.float32)


def remove_dc(x: np.ndarray) -> np.ndarray:
    if x.size == 0:
        return x
    return (x - np.mean(x, axis=0, keepdims=True)).astype(np.float32)


def pan_gains(pan: float) -> tuple[float, float]:
    """等功率声像。"""
    pan = float(max(-1.0, min(1.0, pan)))
    theta = (pan + 1.0) * np.pi / 4.0
    return float(np.cos(theta)), float(np.sin(theta))


def rms(x: np.ndarray) -> float:
    if x.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))
