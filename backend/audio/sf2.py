"""SoundFont 2（.sf2）解析与采样播放。

纯 Python + NumPy：不依赖 FluidSynth。读取 RIFF/sfbk 结构，按 GM bank/program
选择预设与采样，做线性插值重采样、循环点处理与音量包络。

对外只需要 `Sampler`。
"""

from __future__ import annotations

import logging
import mmap
import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

GEN_KEY_RANGE = 43
GEN_VEL_RANGE = 44
GEN_INSTRUMENT = 41
GEN_SAMPLE_ID = 53
GEN_SAMPLE_MODES = 54
GEN_COARSE_TUNE = 51
GEN_FINE_TUNE = 52
GEN_ROOT_KEY = 58
GEN_ATTENUATION = 48
GEN_PAN = 17
GEN_DELAY_ENV = 33
GEN_ATTACK_ENV = 34
GEN_HOLD_ENV = 35
GEN_DECAY_ENV = 36
GEN_SUSTAIN_ENV = 37
GEN_RELEASE_ENV = 38
GEN_KEYNUM_TO_DECAY = 40

DEFAULT_ATTACK = 0.002
DEFAULT_DECAY = 0.6
DEFAULT_RELEASE = 0.35


class SoundFontError(RuntimeError):
    """SoundFont 文件无法解析。"""


@dataclass
class SampleHeader:
    name: str
    start: int
    end: int
    loop_start: int
    loop_end: int
    sample_rate: int
    root_key: int
    correction: int
    sample_type: int


@dataclass
class Zone:
    key_lo: int = 0
    key_hi: int = 127
    vel_lo: int = 0
    vel_hi: int = 127
    sample_id: int = -1
    instrument_id: int = -1
    root_key: int | None = None
    coarse: int = 0
    fine: int = 0
    attenuation: float = 0.0
    loop_mode: int = 0
    delay: float = 0.0
    attack: float = DEFAULT_ATTACK
    hold: float = 0.0
    decay: float = DEFAULT_DECAY
    sustain: float = 0.0
    release: float = DEFAULT_RELEASE

    def matches(self, key: int, velocity: int) -> bool:
        return self.key_lo <= key <= self.key_hi and self.vel_lo <= velocity <= self.vel_hi


@dataclass
class Instrument:
    name: str
    zones: list[Zone] = field(default_factory=list)


@dataclass
class Preset:
    name: str
    bank: int
    program: int
    zones: list[Zone] = field(default_factory=list)


def _ascii(raw: bytes) -> str:
    return raw.split(b"\x00")[0].decode("latin-1", errors="replace").strip()


def _timecents(value: int | None, default: float) -> float:
    if value is None or value <= -32768:
        return default
    seconds = 2.0 ** (float(value) / 1200.0)
    return float(min(60.0, max(0.0, seconds)))


def _zone_from(generators: dict[int, int]) -> Zone:
    zone = Zone()
    key_range = generators.get(GEN_KEY_RANGE)
    if key_range is not None:
        zone.key_lo = key_range & 0xFF
        zone.key_hi = (key_range >> 8) & 0xFF
    vel_range = generators.get(GEN_VEL_RANGE)
    if vel_range is not None:
        zone.vel_lo = vel_range & 0xFF
        zone.vel_hi = (vel_range >> 8) & 0xFF
    if GEN_SAMPLE_ID in generators:
        zone.sample_id = generators[GEN_SAMPLE_ID]
    if GEN_INSTRUMENT in generators:
        zone.instrument_id = generators[GEN_INSTRUMENT]
    root = generators.get(GEN_ROOT_KEY)
    if root is not None and 0 <= root <= 127:
        zone.root_key = root
    zone.coarse = generators.get(GEN_COARSE_TUNE, 0)
    zone.fine = generators.get(GEN_FINE_TUNE, 0)
    zone.attenuation = float(generators.get(GEN_ATTENUATION, 0))
    zone.loop_mode = generators.get(GEN_SAMPLE_MODES, 0)
    zone.delay = _timecents(generators.get(GEN_DELAY_ENV), 0.0)
    zone.attack = _timecents(generators.get(GEN_ATTACK_ENV), DEFAULT_ATTACK)
    zone.hold = _timecents(generators.get(GEN_HOLD_ENV), 0.0)
    zone.decay = _timecents(generators.get(GEN_DECAY_ENV), DEFAULT_DECAY)
    zone.sustain = float(generators.get(GEN_SUSTAIN_ENV, 0))
    zone.release = _timecents(generators.get(GEN_RELEASE_ENV), DEFAULT_RELEASE)
    return zone


class SoundFont:
    """RIFF/sfbk 解析器；采样数据按需从 mmap 读取。"""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if not self.path.exists():
            raise SoundFontError(f"音源文件不存在: {self.path}")
        self._file = open(self.path, "rb")
        try:
            self._mm = mmap.mmap(self._file.fileno(), 0, access=mmap.ACCESS_READ)
        except (OSError, ValueError) as exc:
            self._file.close()
            raise SoundFontError(f"无法读取音源文件: {exc}") from exc

        if self._mm[0:4] != b"RIFF" or self._mm[8:12] != b"sfbk":
            self.close()
            raise SoundFontError("不是合法的 SoundFont 2 文件")
        self._chunks: dict[str, tuple[int, int]] = {}
        self._walk(12, len(self._mm) - 8)

        self.samples = self._parse_samples()
        self.instruments = self._parse_instruments()
        self.presets = self._parse_presets()
        self._sample_cache: dict[int, np.ndarray] = {}
        logger.info(
            "SoundFont 载入：%s（%s 个采样，%s 个预设）",
            self.path.name,
            len(self.samples),
            len(self.presets),
        )

    # ---------- 解析 ----------

    def _walk(self, start: int, total: int) -> None:
        position = start
        while position + 8 <= start + total:
            chunk_id = self._mm[position : position + 4].decode("latin-1")
            size = struct.unpack_from("<I", self._mm, position + 4)[0]
            body = position + 8
            if chunk_id == "LIST":
                kind = self._mm[body : body + 4].decode("latin-1")
                if kind == "pdta":
                    self._walk(body + 4, size - 4)
                elif kind == "sdta":
                    self._walk(body + 4, size - 4)
            else:
                self._chunks[chunk_id] = (body, size)
            position = body + size + (size & 1)

    def _rows(self, chunk: str, row_size: int) -> list[bytes]:
        if chunk not in self._chunks:
            return []
        offset, size = self._chunks[chunk]
        return [self._mm[offset + i * row_size : offset + (i + 1) * row_size] for i in range(size // row_size)]

    def _parse_samples(self) -> list[SampleHeader]:
        samples: list[SampleHeader] = []
        for row in self._rows("shdr", 46):
            name = _ascii(row[0:20])
            start, end, loop_start, loop_end, rate = struct.unpack_from("<IIIII", row, 20)
            root, correction, _link, sample_type = struct.unpack_from("<BbHH", row, 40)
            if end <= start:
                continue
            samples.append(
                SampleHeader(
                    name=name,
                    start=start,
                    end=end,
                    loop_start=loop_start,
                    loop_end=loop_end,
                    sample_rate=rate or 44100,
                    root_key=root if root <= 127 else 60,
                    correction=correction,
                    sample_type=sample_type,
                )
            )
        return samples

    def _parse_generators(self, bag_chunk: str, gen_chunk: str) -> list[list[dict[int, int]]]:
        bags = self._rows(bag_chunk, 4)
        gens = self._rows(gen_chunk, 4)
        if not bags:
            return []
        starts = [struct.unpack_from("<H", row, 0)[0] for row in bags]
        zones: list[list[dict[int, int]]] = []
        boundary = starts + [len(gens)]
        for index in range(len(starts)):
            values: dict[int, int] = {}
            for gen_index in range(boundary[index], boundary[index + 1]):
                if gen_index >= len(gens):
                    break
                operator, amount = struct.unpack("<HH", gens[gen_index])
                values[operator] = struct.unpack("<h", struct.pack("<H", amount))[0]
            zones.append(values)
        return zones

    def _parse_instruments(self) -> list[Instrument]:
        headers = self._rows("inst", 22)
        zone_generators = self._parse_generators("ibag", "igen")
        bag_count = len(zone_generators)
        instruments: list[Instrument] = []
        for index, row in enumerate(headers):
            name = _ascii(row[0:20])
            bag_index = struct.unpack_from("<H", row, 20)[0]
            if index + 1 < len(headers):
                next_bag = struct.unpack_from("<H", headers[index + 1], 20)[0]
            else:
                next_bag = bag_count
            instrument = Instrument(name=name, zones=[])
            merged_global: dict[int, int] = {}
            for generators in zone_generators[bag_index:next_bag]:
                if GEN_SAMPLE_ID not in generators:
                    merged_global.update(generators)
                    continue
                merged = dict(merged_global)
                merged.update(generators)
                instrument.zones.append(_zone_from(merged))
            instruments.append(instrument)
        return instruments

    def _parse_presets(self) -> list[Preset]:
        headers = self._rows("phdr", 38)
        zone_generators = self._parse_generators("pbag", "pgen")
        presets: list[Preset] = []
        for index, row in enumerate(headers):
            name = _ascii(row[0:20])
            program, bank, bag_index = struct.unpack_from("<HHH", row, 20)
            if index + 1 < len(headers):
                next_bag = struct.unpack_from("<HHH", headers[index + 1], 20)[2]
            else:
                next_bag = len(zone_generators)
            preset = Preset(name=name, bank=bank, program=program)
            merged_global: dict[int, int] = {}
            for generators in zone_generators[bag_index:next_bag]:
                if GEN_INSTRUMENT not in generators:
                    merged_global.update(generators)
                    continue
                merged = dict(merged_global)
                merged.update(generators)
                preset.zones.append(_zone_from(merged))
            if preset.zones:
                presets.append(preset)
        return presets

    # ---------- 采样数据 ----------

    def sample_pcm(self, index: int) -> np.ndarray:
        cached = self._sample_cache.get(index)
        if cached is not None:
            return cached
        if not (0 <= index < len(self.samples)):
            raise SoundFontError(f"采样索引越界: {index}")
        header = self.samples[index]
        offset, _size = self._chunks["smpl"]
        start = offset + header.start * 2
        end = offset + header.end * 2
        raw = self._mm[start:end]
        pcm = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        if header.sample_type in (2, 4):  # 立体声成对样本只取左声道（每两个点一个）
            pcm = pcm[0::2]
        self._sample_cache[index] = pcm
        return pcm

    def close(self) -> None:
        mm = getattr(self, "_mm", None)
        if mm is not None:
            try:
                mm.close()
            except (BufferError, ValueError):
                pass
            self._mm = None
        file = getattr(self, "_file", None)
        if file is not None:
            file.close()
            self._file = None


class Sampler:
    """把音符渲染为采样波形（单声道 float32）。"""

    MAX_SAMPLE_CACHE = 96

    def __init__(self, soundfont: SoundFont, sample_rate: int = 44100) -> None:
        self.sf = soundfont
        self.sr = int(sample_rate)
        self._by_program: dict[tuple[int, int], Preset] = {}
        for preset in soundfont.presets:
            self._by_program.setdefault((preset.bank, preset.program), preset)

    def has_program(self, program: int, bank: int = 0) -> bool:
        return (bank, program) in self._by_program or (0, program) in self._by_program

    def _preset(self, program: int, bank: int) -> Preset | None:
        return self._by_program.get((bank, program)) or self._by_program.get((0, program))

    def render(
        self,
        program: int,
        midi: int,
        velocity: int,
        duration: float,
        *,
        bank: int = 0,
        release: float | None = None,
    ) -> np.ndarray | None:
        preset = self._preset(program, bank)
        if preset is None:
            return None
        preset_zone = next((zone for zone in preset.zones if zone.matches(midi, velocity)), None)
        if preset_zone is None:
            return None
        instrument_id = preset_zone.instrument_id
        if not (0 <= instrument_id < len(self.sf.instruments)):
            return None
        instrument = self.sf.instruments[instrument_id]
        zone = next((item for item in instrument.zones if item.matches(midi, velocity)), None)
        if zone is None or zone.sample_id < 0 or zone.sample_id >= len(self.sf.samples):
            return None
        return self._render_zone(preset_zone, zone, midi, velocity, duration, release)

    def _render_zone(
        self,
        preset_zone: Zone,
        zone: Zone,
        midi: int,
        velocity: int,
        duration: float,
        release_override: float | None = None,
    ) -> np.ndarray | None:
        header = self.sf.samples[zone.sample_id]
        try:
            pcm = self.sf.sample_pcm(zone.sample_id)
        except SoundFontError:
            return None
        if pcm.size < 8:
            return None

        root = zone.root_key if zone.root_key is not None else header.root_key
        cents = (midi - root) * 100.0
        cents += (zone.coarse + preset_zone.coarse) * 100.0
        cents += zone.fine + preset_zone.fine
        cents -= header.correction
        rate = (2.0 ** (cents / 1200.0)) * (header.sample_rate / float(self.sr))
        if rate <= 0 or not np.isfinite(rate):
            return None

        release = max(
            0.02,
            min(6.0, release_override if release_override is not None else zone.release),
        )
        delay = max(0.0, zone.delay)
        total = int((delay + duration + release) * self.sr)
        total = max(1, min(total, int(30.0 * self.sr)))
        note_len = int((delay + duration) * self.sr)

        positions = np.arange(total, dtype=np.float64) * rate
        loop_len = header.loop_end - header.loop_start
        looping = zone.loop_mode in (1, 3) and loop_len > 32
        if looping:
            loop_start = float(header.loop_start - header.start)
            loop_end = float(header.loop_end - header.start)
            over = positions >= loop_end
            if np.any(over):
                positions[over] = loop_start + np.mod(positions[over] - loop_start, loop_end - loop_start)
        last = float(len(pcm) - 2)
        positions = np.clip(positions, 0.0, last)
        base = np.floor(positions).astype(np.int64)
        frac = (positions - base).astype(np.float32)
        nxt = base + 1
        if looping:
            loop_start_i = max(0, header.loop_start - header.start)
            loop_end_i = min(len(pcm) - 1, header.loop_end - header.start)
            wrap = nxt >= loop_end_i
            if np.any(wrap):
                nxt = nxt.copy()
                period = max(1, loop_end_i - loop_start_i)
                nxt[wrap] = loop_start_i + (nxt[wrap] - loop_start_i) % period
        nxt = np.clip(nxt, 0, len(pcm) - 1)
        wave = pcm[base] * (1.0 - frac) + pcm[nxt] * frac

        # 未循环且样本提前结束时，自然留下静音尾巴
        beyond = positions >= last
        if np.any(beyond):
            wave[beyond] = 0.0

        env = _volume_envelope(
            total,
            note_len,
            self.sr,
            delay=delay,
            attack=zone.attack,
            hold=zone.hold,
            decay=zone.decay,
            sustain=zone.sustain,
            release=release,
        )
        attenuation = zone.attenuation + preset_zone.attenuation
        gain = float(10.0 ** (-attenuation / 200.0))
        out = wave * env * gain

        peak = float(np.max(np.abs(out))) if out.size else 0.0
        if peak < 1e-5:
            return None
        # 音源内部电平差异很大，统一到接近满幅，动态仍由力度层与轨道增益决定
        out = out * min(4.0, 0.55 / peak)
        return out.astype(np.float32)


def _volume_envelope(
    total: int,
    note_len: int,
    sr: int,
    *,
    delay: float,
    attack: float,
    hold: float,
    decay: float,
    sustain: float,
    release: float,
) -> np.ndarray:
    """SF2 音量包络：delay → attack → hold → decay → sustain → release。"""
    sustain_amp = float(10.0 ** (-max(0.0, sustain) / 200.0))
    env = np.full(total, sustain_amp, dtype=np.float32)
    delay_n = min(total, int(delay * sr))
    if delay_n > 0:
        env[:delay_n] = 0.0

    position = delay_n
    attack_n = min(total - position, max(1, int(attack * sr)))
    if attack_n > 0:
        env[position : position + attack_n] = np.linspace(0.0, 1.0, attack_n, dtype=np.float32)
        position += attack_n

    hold_n = min(total - position, int(hold * sr))
    if hold_n > 0:
        env[position : position + hold_n] = 1.0
        position += hold_n

    decay_n = min(total - position, int(decay * sr))
    if decay_n > 0:
        curve = np.exp(-np.linspace(0.0, 3.0, decay_n, dtype=np.float32))
        env[position : position + decay_n] = sustain_amp + (1.0 - sustain_amp) * curve
        position += decay_n

    if position < total:
        env[position:] = sustain_amp

    note_end = min(note_len, total)
    release_n = max(1, total - note_end)
    start_level = float(env[max(0, note_end - 1)]) if note_end > 0 else sustain_amp
    env[note_end:] = start_level * np.exp(
        -np.linspace(0.0, 3.5, release_n, dtype=np.float32)
    )
    return np.clip(env, 0.0, 1.0)
