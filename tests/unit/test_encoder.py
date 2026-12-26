"""WAV 写入与 FFmpeg 转码。"""

import numpy as np
import pytest
from scipy.io import wavfile

from backend.audio import encoder


def sine(seconds=0.5, sr=44100):
    t = np.arange(int(sr * seconds)) / sr
    wave = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    return np.repeat(wave[:, None], 2, axis=1)


def test_write_wav(tmp_path):
    path = tmp_path / "out.wav"
    encoder.write_wav(path, sine(), 44100)
    assert path.exists() and path.stat().st_size > 1000
    rate, data = wavfile.read(path)
    assert rate == 44100
    assert data.ndim == 2 and data.shape[1] == 2


def test_transcode_mp3(tmp_path):
    wav = tmp_path / "in.wav"
    encoder.write_wav(wav, sine(), 44100)
    target = tmp_path / "out.mp3"
    encoder.transcode(wav, target, "mp3")
    assert target.exists() and target.stat().st_size > 1000
    assert encoder.probe_duration(target) > 0.2


def test_encode_returns_size(tmp_path):
    target = tmp_path / "encoded.wav"
    size = encoder.encode(sine(), 44100, target, "wav")
    assert size > 0 and target.exists()


def test_missing_ffmpeg(monkeypatch, tmp_path):
    monkeypatch.setattr(encoder, "_resolve_tool", lambda name: None)
    assert encoder.ffmpeg_available() is False
    wav = tmp_path / "in.wav"
    encoder.write_wav(wav, sine(), 44100)
    with pytest.raises(encoder.AudioEncodeError):
        encoder.transcode(wav, tmp_path / "out.mp3", "mp3")


def test_probe_missing_file(tmp_path):
    assert encoder.probe_duration(tmp_path / "none.mp3") == 0.0
