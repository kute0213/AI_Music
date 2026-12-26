"""发声器：把单个音符合成为波形。"""

from __future__ import annotations

import logging

import numpy as np

from backend.audio import soundfont_store
from backend.audio.drums import DRUM_MAP
from backend.audio.note import midi_to_freq, note_to_midi
from backend.audio.synth import dsp

logger = logging.getLogger(__name__)

ENGINES = {"additive", "fm", "karplus", "subtractive", "formant", "noise", "combo", "drum"}

# 单个音符最大渲染时长（秒），防止超长音符拖垮渲染
MAX_NOTE_SECONDS = 12.0
# 释音（含延音踏板）上限，与 score.py 的 MAX_RELEASE 一致
MAX_RELEASE_SECONDS = 6.0


def _render_sampled(
    preset: dict,
    midi: int,
    duration: float,
    velocity: int,
    sr: int,
    *,
    bank: int = 0,
    release: float | None = None,
) -> np.ndarray | None:
    """优先用 SoundFont 采样；未安装/无对应预设时返回 None。"""
    try:
        if not soundfont_store.enabled():
            return None
        sampler = soundfont_store.get_sampler(sr)
        if sampler is None:
            return None
        return sampler.render(
            int(preset.get("gm_program", 0)),
            int(midi),
            int(velocity),
            float(duration),
            bank=bank,
            release=release,
        )
    except Exception as exc:  # noqa: BLE001 - 采样失败时静默回退到合成
        logger.debug("采样渲染失败，回退合成：%s", exc)
        return None


def render_note(
    preset: dict,
    pitch: str | int,
    duration: float,
    velocity: int,
    sr: int,
    rng: np.random.Generator,
    release: float | None = None,
) -> np.ndarray:
    """按乐器预设渲染单音，返回 float32 单声道。

    release 为轨道级释音时间（秒）；None 时使用乐器预设值（真实乐器的自然余音）。
    """
    params = preset["params"]
    velocity = int(max(1, min(127, velocity)))
    amp = (velocity / 127.0) ** 1.4
    bright = 0.6 + 0.4 * (velocity / 127.0)
    duration = float(max(0.05, min(MAX_NOTE_SECONDS, duration)))
    release = float(max(0.02, min(MAX_RELEASE_SECONDS, release if release is not None else params.get("release", 0.25))))

    if preset["engine"] == "drum":
        key = str(pitch)
        if key not in DRUM_MAP:
            raise ValueError(f"未知鼓件: {key}")
        sampled = _render_sampled(preset, DRUM_MAP[key], duration, velocity, sr, bank=128)
        if sampled is not None:
            return (sampled * amp).astype(np.float32)
        wave = _render_drum(key, velocity, sr, rng)
        return (wave * amp).astype(np.float32)

    midi = note_to_midi(pitch)
    sampled = _render_sampled(preset, midi, duration, velocity, sr, release=release)
    if sampled is not None:
        return (sampled * amp).astype(np.float32)

    f0 = midi_to_freq(midi)
    n_note = max(1, int(duration * sr))
    n_rel = int(release * sr)

    engine = preset["engine"]
    if engine == "additive":
        wave = _additive(params, f0, n_note, n_rel, sr, rng, bright)
    elif engine == "fm":
        wave = _fm(params, f0, n_note, n_rel, sr, rng, bright)
    elif engine == "karplus":
        wave = _karplus(params, f0, n_note, n_rel, sr, rng, bright)
    elif engine == "subtractive":
        wave = _subtractive(params, f0, n_note, n_rel, sr, rng, bright)
    elif engine == "formant":
        wave = _formant(params, f0, n_note, n_rel, sr, rng, bright)
    elif engine == "noise":
        wave = _noise_voice(params, f0, n_note, n_rel, sr, rng, bright)
    elif engine == "combo":
        wave = _combo(params, f0, n_note, n_rel, sr, rng, bright)
    else:
        raise ValueError(f"未知发声法: {engine}")

    wave = dsp.smooth_edges(wave.astype(np.float32), sr, 3.0)
    return (wave * amp).astype(np.float32)


def _envelope(params: dict, n_note: int, n_rel: int, sr: int) -> np.ndarray:
    return dsp.adsr_envelope(
        n_note,
        n_rel,
        sr,
        float(params.get("attack", 0.005)),
        float(params.get("decay", 1.2)),
        float(params.get("sustain", 0.2)),
    )


def _noise_burst(params: dict, n: int, sr: int, rng: np.random.Generator, amount: float) -> np.ndarray:
    if amount <= 0:
        return np.zeros(n, dtype=np.float32)
    band = params.get("noise_band") or (1200.0, 3800.0)
    noise = dsp.make_noise(n, rng) * amount
    return dsp.bandpass(noise, float(band[0]), sr, q=0.9) + dsp.bandpass(
        noise, float(band[1]), sr, q=0.9
    )


def _additive(params, f0, n_note, n_rel, sr, rng, bright) -> np.ndarray:
    total = n_note + n_rel
    t = dsp.t_axis(total, sr)
    env = _envelope(params, n_note, n_rel, sr)
    partials = int(params.get("partials", 10))
    inharmonicity = float(params.get("inharmonicity", 0.0))
    slope = float(params.get("slope", 1.2))
    decay_base = float(params.get("partial_decay", 2.5))
    # 击弦/击槌位置：靠近端点会削弱特定次谐波（钢琴 1/7 弦长）
    strike = float(params.get("strike_position", 0.0))

    wave = np.zeros(total, dtype=np.float32)
    for index in range(1, partials + 1):
        freq = f0 * index * np.sqrt(1.0 + inharmonicity * index * index)
        if freq >= sr * 0.45:
            break
        amplitude = (1.0 / (index ** slope)) * (bright ** (index * 0.35))
        if strike > 0:
            amplitude *= abs(np.sin(np.pi * index * strike)) + 0.12
        tau = max(0.05, decay_base / (index ** 0.7))
        phase = rng.uniform(0, 2 * np.pi)
        wave += (amplitude * np.exp(-t / tau) * np.sin(2 * np.pi * freq * t + phase)).astype(np.float32)

    # 起音噪声（击槌/拨片/气声）
    noise_amount = float(params.get("noise", 0.0))
    if noise_amount > 0:
        burst_n = min(total, int(0.03 * sr))
        burst = _noise_burst(params, burst_n, sr, rng, noise_amount * bright)
        wave[:burst_n] += burst * np.linspace(1.0, 0.0, burst_n, dtype=np.float32)

    # 低频冲击（琴槌/鼓皮），让起音更"实体"
    thump = float(params.get("thump", 0.0))
    if thump > 0:
        thump_n = min(total, int(0.08 * sr))
        tt = dsp.t_axis(thump_n, sr)
        wave[:thump_n] += (
            thump * np.sin(2.0 * np.pi * 70.0 * tt) * np.exp(-tt / 0.018)
        ).astype(np.float32)

    return wave * env


def _fm(params, f0, n_note, n_rel, sr, rng, bright) -> np.ndarray:
    total = n_note + n_rel
    t = dsp.t_axis(total, sr)
    env = _envelope(params, n_note, n_rel, sr)
    ratio = float(params.get("fm_ratio", 1.0))
    index = float(params.get("fm_index", 2.0)) * bright
    tau = max(0.02, float(params.get("fm_tau", 0.35)))

    modulator = np.sin(2.0 * np.pi * f0 * ratio * t)
    mod_index = index * np.exp(-t / tau)
    wave = np.sin(2.0 * np.pi * f0 * t + mod_index * modulator)

    tine = float(params.get("fm_tine", 0.0))
    if tine > 0:
        wave += tine * np.sin(2.0 * np.pi * f0 * 4.0 * t) * np.exp(-t / 0.25)

    wave = wave.astype(np.float32) * env
    if float(params.get("noise", 0.0)) > 0:
        wave[: int(0.01 * sr)] += _noise_burst(
            params, int(0.01 * sr), sr, rng, float(params.get("noise", 0.0))
        )
    return wave


def _karplus(params, f0, n_note, n_rel, sr, rng, bright) -> np.ndarray:
    total = n_note + n_rel
    period = int(max(2, round(sr / max(20.0, f0))))
    damp = float(params.get("ks_damp", 0.997))
    ks_bright = float(params.get("ks_bright", 0.5))

    buf = rng.uniform(-1.0, 1.0, period).astype(np.float32)
    # 拨弦位置梳状滤波，越靠近端点越亮
    pick_pos = max(1, int(period * 0.18))
    buf -= np.roll(buf, pick_pos) * 0.5
    buf /= max(1e-6, float(np.max(np.abs(buf))))

    out = np.zeros(total, dtype=np.float32)
    for start in range(0, total, period):
        end = min(total, start + period)
        out[start:end] = buf[: end - start]
        averaged = 0.5 * (buf + np.roll(buf, 1))
        buf = (damp * (ks_bright * averaged + (1.0 - ks_bright) * buf)).astype(np.float32)

    env = dsp.adsr_envelope(n_note, n_rel, sr, 0.002, 0.01, 1.0)
    out *= env

    pick = float(params.get("pick_noise", 0.0))
    if pick > 0:
        burst_n = min(total, int(0.008 * sr))
        out[:burst_n] += _noise_burst(params, burst_n, sr, rng, pick * bright)
    return out


def _freq_curve(f0: float, total: int, sr: int, params: dict) -> np.ndarray | None:
    """瞬时频率曲线：起音滑音 + 真实颤音（音高调制，而不是音量抖动）。"""
    t = dsp.t_axis(total, sr)
    cents = np.zeros(total, dtype=np.float64)
    drop = float(params.get("pitch_drop", 0.0))
    if abs(drop) > 0.01:
        tau = max(0.005, float(params.get("pitch_drop_tau", 0.04)))
        cents = cents + drop * np.exp(-t / tau)
    rate = float(params.get("vibrato_rate", 0.0))
    depth = float(params.get("vibrato_depth", 0.0))
    if rate > 0 and depth > 0:
        delay = float(params.get("vibrato_delay", 0.12))
        fade = np.clip((t - delay) / 0.35, 0.0, 1.0)
        cents = cents + depth * np.sin(2.0 * np.pi * rate * t) * fade
    if not np.any(cents):
        return None
    return (f0 * np.power(2.0, cents / 1200.0)).astype(np.float64)


def _detuned_saw(f0, total, sr, params, rng, freqs=None) -> np.ndarray:
    voices = int(max(1, params.get("voices", 1)))
    detune = float(params.get("detune_cents", 0.0))
    wave = np.zeros(total, dtype=np.float32)
    for index in range(voices):
        offset = 0.0 if voices == 1 else (index / (voices - 1) - 0.5) * 2.0 * detune
        ratio = 2.0 ** (offset / 1200.0)
        base = freqs * ratio if freqs is not None else f0 * ratio
        wave += dsp.bandlimited_saw(base, total, sr, phase=rng.uniform(0, 1))
    return wave / max(1, voices)


def _subtractive(params, f0, n_note, n_rel, sr, rng, bright) -> np.ndarray:
    total = n_note + n_rel
    env = _envelope(params, n_note, n_rel, sr)

    wave = _detuned_saw(f0, total, sr, params, rng, freqs=_freq_curve(f0, total, sr, params))

    cutoff = float(params.get("filter_cutoff", 0.0))
    if cutoff > 0:
        env_amount = float(params.get("filter_env", 0.0)) * bright
        wave = dsp.time_varying_lowpass(
            wave,
            sr,
            cutoff + env_amount,
            cutoff,
            float(params.get("filter_tau", 0.25)),
            float(params.get("filter_q", 0.9)),
        )

    return wave * env


def _formant(params, f0, n_note, n_rel, sr, rng, bright) -> np.ndarray:
    total = n_note + n_rel
    env = _envelope(params, n_note, n_rel, sr)

    source = _detuned_saw(f0, total, sr, params, rng, freqs=_freq_curve(f0, total, sr, params))

    formants = params.get("formants") or ()
    gains = params.get("formant_gains") or ()
    if formants:
        out = np.zeros(total, dtype=np.float32)
        for index, freq in enumerate(formants):
            gain = float(gains[index]) if index < len(gains) else 0.5
            out += dsp.bandpass(source, float(freq), sr, q=6.0) * gain
        out += dsp.lowpass(source, max(300.0, f0 * 3.0), sr) * 0.25
        source = out

    # 弓毛/簧片气噪：整段持续，但随包络起伏
    noise_amount = float(params.get("noise", 0.0))
    if noise_amount > 0:
        band = params.get("noise_band") or (2000.0, 6000.0)
        breath = dsp.make_noise(total, rng)
        breath = dsp.bandpass(breath, float(band[0]), sr, q=0.9) + dsp.bandpass(
            breath, float(band[1]), sr, q=0.9
        )
        breath = dsp.lowpass(breath, float(band[1]) * 1.2, sr)
        breath *= (0.12 + 0.88 * env) * noise_amount * bright * 0.6
        source = source + breath

    return source * env


def _noise_voice(params, f0, n_note, n_rel, sr, rng, bright) -> np.ndarray:
    total = n_note + n_rel
    env = _envelope(params, n_note, n_rel, sr)
    band = params.get("noise_band") or (3000.0, 9000.0)
    noise = dsp.make_noise(total, rng)
    wave = (dsp.bandpass(noise, float(band[0]), sr, q=1.0) + dsp.bandpass(
        noise, float(band[1]), sr, q=1.0
    )) * 0.5
    if float(params.get("filter_cutoff", 0.0)) > 0:
        wave = dsp.lowpass(wave, float(params["filter_cutoff"]), sr)
    return wave.astype(np.float32) * env


def _combo(params, f0, n_note, n_rel, sr, rng, bright) -> np.ndarray:
    """混合：加法基底 + 失谐锯齿 + 噪声 + 可选共振峰/滤波。"""
    total = n_note + n_rel
    t = dsp.t_axis(total, sr)
    env = _envelope(params, n_note, n_rel, sr)
    curve = _freq_curve(f0, total, sr, params)

    partials = int(min(8, params.get("partials", 6)))
    slope = float(params.get("slope", 1.3))
    base = np.zeros(total, dtype=np.float32)
    for index in range(1, partials + 1):
        freq = f0 * index
        if freq >= sr * 0.45:
            break
        phase = rng.uniform(0, 6.28)
        if curve is None:
            partial = np.sin(2.0 * np.pi * freq * t + phase)
        else:
            partial = np.sin(2.0 * np.pi * np.cumsum(curve * index) / sr + phase)
        base += (partial / (index ** slope)).astype(np.float32)

    body = _detuned_saw(f0, total, sr, params, rng, freqs=curve) * 0.45
    wave = base * 0.6 + body

    formants = params.get("formants") or ()
    if formants:
        gains = params.get("formant_gains") or ()
        out = np.zeros(total, dtype=np.float32)
        for index, freq in enumerate(formants):
            gain = float(gains[index]) if index < len(gains) else 0.5
            out += dsp.bandpass(wave, float(freq), sr, q=6.0) * gain
        wave = out + wave * 0.2

    cutoff = float(params.get("filter_cutoff", 0.0))
    if cutoff > 0:
        wave = dsp.time_varying_lowpass(
            wave,
            sr,
            cutoff + float(params.get("filter_env", 0.0)) * bright,
            cutoff,
            float(params.get("filter_tau", 0.3)),
            float(params.get("filter_q", 0.8)),
        )

    noise_amount = float(params.get("noise", 0.0))
    if noise_amount > 0:
        wave += _noise_burst(params, total, sr, rng, noise_amount * bright * 0.6)

    return wave.astype(np.float32) * env


# ---------------- 鼓组 ----------------

def _perc_env(total: int, sr: int, decay: float, attack: float = 0.002) -> np.ndarray:
    t = dsp.t_axis(total, sr)
    env = np.exp(-t / max(0.01, decay)).astype(np.float32)
    attack_n = max(2, int(attack * sr))
    if attack_n < total:
        env[:attack_n] *= np.linspace(0.0, 1.0, attack_n, dtype=np.float32)
    return env


def _render_drum(key: str, velocity: int, sr: int, rng: np.random.Generator) -> np.ndarray:
    v = velocity / 127.0
    if key == "kick":
        total = int(0.55 * sr)
        t = dsp.t_axis(total, sr)
        freq = 45.0 + 90.0 * np.exp(-t / 0.045)
        phase = np.cumsum(freq) / sr
        body = np.sin(2.0 * np.pi * phase)
        click = rng.standard_normal(min(total, int(0.008 * sr))).astype(np.float32) * 0.35
        out = body * _perc_env(total, sr, 0.18)
        out[: len(click)] += click
        return dsp.lowpass(out.astype(np.float32), 4000.0, sr)
    if key == "snare":
        total = int(0.3 * sr)
        t = dsp.t_axis(total, sr)
        tone = np.sin(2.0 * np.pi * 185.0 * t) * _perc_env(total, sr, 0.06)
        noise = rng.standard_normal(total).astype(np.float32)
        noise = dsp.bandpass(noise, 2200.0, sr, q=0.6) * _perc_env(total, sr, 0.11)
        return (tone * 0.5 + noise * 0.8).astype(np.float32)
    if key == "rim":
        total = int(0.08 * sr)
        noise = rng.standard_normal(total).astype(np.float32)
        tone = np.sin(2.0 * np.pi * 1200.0 * dsp.t_axis(total, sr))
        return (dsp.highpass(noise, 1500.0, sr) * 0.6 + tone * 0.5) * _perc_env(total, sr, 0.02)
    if key == "clap":
        total = int(0.35 * sr)
        out = np.zeros(total, dtype=np.float32)
        for index, offset in enumerate((0.0, 0.009, 0.018)):
            start = int(offset * sr)
            length = min(total - start, int(0.12 * sr))
            if length <= 0:
                continue
            burst = rng.standard_normal(length).astype(np.float32)
            burst = dsp.bandpass(burst, 1500.0, sr, q=0.8)
            burst *= np.exp(-np.arange(length) / (sr * 0.02)).astype(np.float32)
            out[start : start + length] += burst * (0.9 if index == 0 else 0.6)
        tail = rng.standard_normal(int(0.25 * sr)).astype(np.float32)
        tail = dsp.bandpass(tail, 1800.0, sr, q=0.7) * _perc_env(len(tail), sr, 0.09)
        out[int(0.01 * sr) : int(0.01 * sr) + len(tail)] += tail[: total - int(0.01 * sr)] * 0.4
        return out
    if key in {"hihat_closed", "hihat_open"}:
        decay = 0.055 if key == "hihat_closed" else 0.42
        total = int(decay * 3.2 * sr)
        noise = rng.standard_normal(total).astype(np.float32)
        wave = dsp.highpass(noise, 7200.0, sr)
        return (wave * _perc_env(total, sr, decay)).astype(np.float32) * 0.6
    if key in {"tom_low", "tom_mid", "tom_high"}:
        base = {"tom_low": 150.0, "tom_mid": 210.0, "tom_high": 280.0}[key]
        total = int(0.45 * sr)
        t = dsp.t_axis(total, sr)
        freq = base * (1.0 + 0.35 * np.exp(-t / 0.06))
        phase = np.cumsum(freq) / sr
        body = np.sin(2.0 * np.pi * phase) * _perc_env(total, sr, 0.2)
        noise = rng.standard_normal(total).astype(np.float32)
        noise = dsp.bandpass(noise, base * 3.0, sr, q=0.8) * _perc_env(total, sr, 0.06) * 0.25
        return (body + noise).astype(np.float32)
    if key == "crash":
        total = int(1.9 * sr)
        noise = rng.standard_normal(total).astype(np.float32)
        wave = dsp.highpass(noise, 4200.0, sr)
        t = dsp.t_axis(total, sr)
        metal = np.zeros(total, dtype=np.float32)
        for freq in (3150.0, 4470.0, 5860.0, 7300.0):
            metal += np.sin(2.0 * np.pi * freq * t + rng.uniform(0, 6.28)) / 4.0
        return (wave * 0.7 + metal * 0.3) * _perc_env(total, sr, 0.9)
    if key == "ride":
        total = int(1.2 * sr)
        noise = rng.standard_normal(total).astype(np.float32)
        wave = dsp.highpass(noise, 5500.0, sr)
        t = dsp.t_axis(total, sr)
        ping = np.sin(2.0 * np.pi * 5400.0 * t) * _perc_env(total, sr, 0.5)
        return (wave * 0.5 + ping * 0.4) * _perc_env(total, sr, 0.6)
    if key == "shaker":
        total = int(0.16 * sr)
        noise = rng.standard_normal(total).astype(np.float32)
        wave = dsp.highpass(noise, 5200.0, sr)
        env = np.exp(-np.arange(total) / (sr * 0.03)).astype(np.float32)
        env[: int(0.01 * sr)] *= np.linspace(0.0, 1.0, int(0.01 * sr), dtype=np.float32)
        return (wave * env).astype(np.float32) * 0.5
    if key == "tambourine":
        total = int(0.4 * sr)
        noise = rng.standard_normal(total).astype(np.float32)
        wave = dsp.highpass(noise, 6500.0, sr)
        t = dsp.t_axis(total, sr)
        jingle = np.sin(2.0 * np.pi * 8200.0 * t) * 0.3
        return (wave + jingle) * _perc_env(total, sr, 0.18)
    if key == "cowbell":
        total = int(0.35 * sr)
        t = dsp.t_axis(total, sr)
        wave = (np.sign(np.sin(2.0 * np.pi * 540.0 * t)) * 0.5
                + np.sign(np.sin(2.0 * np.pi * 800.0 * t)) * 0.5)
        return (wave * _perc_env(total, sr, 0.12)).astype(np.float32) * 0.5
    # 兜底：军鼓
    total = int(0.2 * sr)
    noise = rng.standard_normal(total).astype(np.float32)
    return (dsp.bandpass(noise, 2000.0, sr) * _perc_env(total, sr, 0.08)).astype(np.float32)
