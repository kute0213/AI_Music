"""SoundFont 解析与采样播放（构造一个最小 .sf2）。"""

import struct

import numpy as np
import pytest

from backend.audio.sf2 import Sampler, SoundFont, SoundFontError


def _chunk(chunk_id: bytes, data: bytes) -> bytes:
    padding = b"\x00" if len(data) % 2 else b""
    return chunk_id + struct.pack("<I", len(data)) + data + padding


def _list(kind: bytes, data: bytes) -> bytes:
    return _chunk(b"LIST", kind + data)


def _build_sf2(path, seconds=0.5, rate=44100, freq=440.0) -> None:
    frames = int(seconds * rate)
    t = np.arange(frames) / rate
    pcm = (np.sin(2 * np.pi * freq * t) * 0.8 * 32767).astype("<i2")

    shdr = struct.pack(
        "<20sIIIIIBbHH",
        b"tone",
        0,
        frames,
        0,
        frames,
        rate,
        69,
        0,
        0,
        1,
    ) + struct.pack("<20sIIIIIBbHH", b"EOS", 0, 0, 0, 0, 0, 0, 0, 0, 0)

    phdr = struct.pack("<20sHHHIII", b"preset", 0, 0, 0, 0, 0, 0)
    phdr += struct.pack("<20sHHHIII", b"EOP", 0, 0, 1, 0, 0, 0)
    pbag = struct.pack("<HHHH", 0, 0, 1, 0)
    pgen = struct.pack("<HH", 41, 0)

    inst = struct.pack("<20sH", b"inst", 0)
    inst += struct.pack("<20sH", b"EOI", 1)
    ibag = struct.pack("<HHHH", 0, 0, 2, 0)
    igen = struct.pack("<HHHH", 53, 0, 58, 69)

    pdta = (
        _chunk(b"phdr", phdr)
        + _chunk(b"pbag", pbag)
        + _chunk(b"pmod", b"")
        + _chunk(b"pgen", pgen)
        + _chunk(b"inst", inst)
        + _chunk(b"ibag", ibag)
        + _chunk(b"imod", b"")
        + _chunk(b"igen", igen)
        + _chunk(b"shdr", shdr)
    )
    body = _list(b"sdta", _chunk(b"smpl", pcm.tobytes())) + _list(b"pdta", pdta)
    riff = b"RIFF" + struct.pack("<I", len(body) + 4) + b"sfbk" + body
    path.write_bytes(riff)


@pytest.fixture()
def soundfont(tmp_path):
    path = tmp_path / "tiny.sf2"
    _build_sf2(path)
    font = SoundFont(path)
    yield font
    font.close()


def test_parse_minimal_soundfont(soundfont):
    assert len(soundfont.samples) == 1
    assert len(soundfont.presets) == 1
    assert soundfont.presets[0].program == 0
    assert soundfont.samples[0].root_key == 69


def test_render_sample_pitch(soundfont):
    sampler = Sampler(soundfont, 44100)
    wave = sampler.render(0, 69, 96, 0.3)
    assert wave is not None
    assert np.isfinite(wave).all()
    assert float(np.max(np.abs(wave))) > 0.1
    spectrum = np.abs(np.fft.rfft(wave))
    peak = float(np.argmax(spectrum) * 44100 / len(wave))
    assert abs(peak - 440.0) < 8.0


def test_missing_program_returns_none(soundfont):
    sampler = Sampler(soundfont, 44100)
    assert sampler.render(90, 60, 96, 0.3) is None


def test_invalid_file(tmp_path):
    path = tmp_path / "bad.sf2"
    path.write_bytes(b"not a soundfont")
    with pytest.raises(SoundFontError):
        SoundFont(path)
