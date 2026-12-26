"""混音引擎：轨道叠加、声像、混响、母带处理。"""

from __future__ import annotations

import numpy as np

from backend.audio.metronome import metronome_track
from backend.audio.score import Score
from backend.audio.synth import dsp, voices
from backend.audio.synth.presets import PRESETS


class SynthEngine:
    """把 Score 渲染为 float32 立体声 (N,2)。"""

    def __init__(
        self,
        score: Score,
        sample_rate: int = 44100,
        seed: int = 20261219,
        with_metronome: bool = False,
    ) -> None:
        self.score = score
        self.sr = int(sample_rate)
        self.seed = int(seed)
        self.with_metronome = bool(with_metronome)

    def render(self, progress_cb=None) -> np.ndarray:
        score = self.score
        seconds = self._render_seconds()
        total = max(int(self.sr * 0.5), int(seconds * self.sr))
        master = np.zeros((total, 2), dtype=np.float32)
        wet_bus = np.zeros((total, 2), dtype=np.float32)
        rng = np.random.default_rng(self.seed)

        active = score.active_tracks()
        track_total = max(1, len(active))

        for index, track in enumerate(active):
            preset = PRESETS.get(track["instrument"], PRESETS["keys_piano_grand"])
            release = self._track_release(track, preset)
            mono = np.zeros(total, dtype=np.float32)
            tempo = max(1, score.tempo)
            samples_per_beat = self.sr * 60.0 / tempo
            swing = float(score.settings.get("swing", 0.0))

            for note in track["notes"]:
                start_beat = float(note["start"])
                if swing > 0 and int(round(start_beat * 2)) % 2 == 1:
                    start_beat += swing * 0.5
                start_sample = int(start_beat * samples_per_beat)
                if start_sample >= total:
                    continue
                duration_sec = float(note["duration"]) * 60.0 / tempo
                try:
                    wave = voices.render_note(
                        preset,
                        note["pitch"],
                        duration_sec,
                        int(note["velocity"]),
                        self.sr,
                        rng,
                        release=release,
                    )
                except (ValueError, TypeError):
                    continue
                end = min(total, start_sample + len(wave))
                if end <= start_sample:
                    continue
                mono[start_sample:end] += wave[: end - start_sample]

            if not np.any(mono):
                self._report(progress_cb, int((index + 1) / track_total * 80))
                continue

            gain = dsp.db_to_gain(float(track.get("gain_db", -3.0)))
            left, right = dsp.pan_gains(float(track.get("pan", 0.0)))
            stereo = np.empty((total, 2), dtype=np.float32)
            stereo[:, 0] = mono * gain * left * 1.4142
            stereo[:, 1] = mono * gain * right * 1.4142

            master += stereo
            send = float(track.get("reverb_send", 0.0))
            if send > 0:
                wet_bus += stereo * send

            self._report(progress_cb, int((index + 1) / track_total * 80))

        self._apply_reverb(master, wet_bus, rng)
        self._report(progress_cb, 85)

        if self.with_metronome:
            click = metronome_track(score, self.sr)
            length = min(total, len(click))
            master[:length] += click[:length]

        master = self._master(master)
        self._report(progress_cb, 100)
        return master.astype(np.float32)

    @staticmethod
    def _track_release(track: dict, preset: dict) -> float:
        """轨道级释音：踩下延音踏板时用踏板释音，否则用轨道/乐器默认值。"""
        pedal = track.get("pedal") and preset.get("pedal", {}).get("supported")
        if pedal:
            value = track.get("pedal_release") or preset.get("pedal", {}).get("release", 3.0)
        else:
            value = track.get("release") or preset.get("params", {}).get("release", 0.25)
        return float(max(0.02, min(6.0, value)))

    def _render_seconds(self) -> float:
        """内容时长 + 末音释音 + 混响尾巴，避免导出把最后的余音切掉。"""
        score = self.score
        content = score.total_beats() * 60.0 / max(1, score.tempo)
        tail = 0.3
        for track in score.active_tracks():
            preset = PRESETS.get(track["instrument"], {})
            if preset.get("engine") == "drum":
                tail = max(tail, 1.3)
                continue
            tail = max(tail, self._track_release(track, preset))
        reverb = score.settings.get("reverb", {})
        if reverb.get("enabled", True):
            tail += min(4.0, float(reverb.get("decay", 2.4)))
        return content + min(6.0, tail)

    def _apply_reverb(self, master: np.ndarray, wet_bus: np.ndarray, rng: np.random.Generator) -> None:
        settings = self.score.settings.get("reverb", {})
        if not settings.get("enabled", True):
            return
        mix = float(settings.get("mix", 0.18))
        if mix <= 0 or not np.any(wet_bus):
            return
        decay = float(settings.get("decay", 2.4))
        ir = dsp.reverb_ir(decay, self.sr, rng)
        wet = dsp.convolve_stereo(wet_bus, ir)
        master += wet * mix

    def _master(self, master: np.ndarray) -> np.ndarray:
        eq = self.score.settings.get("eq", {})
        for channel in range(2):
            column = master[:, channel]
            if float(eq.get("low_db", 0.0)) != 0:
                column = dsp.apply_filter(column, *dsp.biquad("lowshelf", 120.0, self.sr, gain_db=float(eq["low_db"])))
            if float(eq.get("mid_db", 0.0)) != 0:
                column = dsp.apply_filter(column, *dsp.biquad("peaking", 1000.0, self.sr, q=0.9, gain_db=float(eq["mid_db"])))
            if float(eq.get("high_db", 0.0)) != 0:
                column = dsp.apply_filter(column, *dsp.biquad("highshelf", 8000.0, self.sr, gain_db=float(eq["high_db"])))
            master[:, channel] = column

        master = dsp.soft_limit(master, 1.1)
        master = dsp.remove_dc(master)

        gain_db = float(self.score.settings.get("master_gain_db", 0.0))
        if gain_db:
            master = master * dsp.db_to_gain(gain_db)

        return dsp.normalize_peak(master, -1.0)

    @staticmethod
    def _report(callback, value: int) -> None:
        if callback is None:
            return
        try:
            callback(max(0, min(100, int(value))))
        except Exception:
            pass
