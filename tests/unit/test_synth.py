"""发声器：覆盖全部 42 件乐器。"""

import numpy as np
import pytest

from backend.audio.drums import DRUM_ORDER
from backend.audio.synth import voices
from backend.audio.synth.presets import PRESETS


def render(preset, pitch="C4", duration=1.0, velocity=96, seed=1):
    rng = np.random.default_rng(seed)
    return voices.render_note(preset, pitch, duration, velocity, 44100, rng)


def test_all_presets_render():
    assert len(PRESETS) == 42
    rng = np.random.default_rng(7)
    for instrument_id, preset in PRESETS.items():
        pitch = "kick" if preset["engine"] == "drum" else "C4"
        wave = voices.render_note(preset, pitch, 0.8, 90, 44100, rng)
        assert wave.ndim == 1, instrument_id
        assert wave.dtype == np.float32, instrument_id
        assert np.isfinite(wave).all(), instrument_id
        assert float(np.sqrt(np.mean(wave ** 2))) > 1e-4, instrument_id
        assert float(np.max(np.abs(wave))) <= 1.6, instrument_id


def test_deterministic():
    preset = PRESETS["keys_piano_grand"]
    first = render(preset)
    second = render(preset)
    assert np.array_equal(first, second)


def test_duration_matches():
    preset = PRESETS["keys_piano_grand"]
    wave = render(preset, duration=1.0)
    expected = (1.0 + preset["params"]["release"]) * 44100
    assert abs(len(wave) - expected) < 44100 * 0.1


def test_kick_not_silent():
    wave = render(PRESETS["drum_kit_standard"], "kick", 0.5, 110)
    assert float(np.abs(wave).max()) > 0.05


def test_all_drum_keys():
    rng = np.random.default_rng(3)
    preset = PRESETS["drum_kit_standard"]
    for key in DRUM_ORDER:
        wave = voices.render_note(preset, key, 0.4, 100, 44100, rng)
        assert np.isfinite(wave).all(), key
        assert float(np.abs(wave).max()) > 0.01, key


def test_karplus_long_tail_stable():
    preset = PRESETS["pluck_harp"]
    wave = render(preset, duration=6.0, seed=9)
    assert np.isfinite(wave).all()
    assert float(np.max(np.abs(wave))) < 2.0


def test_velocity_affects_level():
    preset = PRESETS["keys_piano_grand"]
    soft = render(preset, velocity=30)
    loud = render(preset, velocity=120)
    assert float(np.sqrt(np.mean(loud ** 2))) > float(np.sqrt(np.mean(soft ** 2)))


def test_unknown_drum_key_raises():
    with pytest.raises(ValueError):
        render(PRESETS["drum_kit_standard"], "triangle", 0.5, 100)
