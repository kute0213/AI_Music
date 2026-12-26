/**
 * 编辑器预览：浏览器 Web Audio 实时合成，无需等待服务端渲染。
 *
 * 关键点：
 * - 25ms 定时器 + 0.25s 前瞻窗口滚动调度，不会一次建出几千个节点。
 * - 包络以「秒」为单位（起音 / 衰减 / 保持 / 释音），音符结束后还有真实尾音。
 * - 主输出带混响卷积（按乐谱 reverb 设置生成脉冲响应），补足空间尾巴。
 * - 播放到结尾后仍留出释音与混响时间再自动停止，不会掐断最后一个和弦。
 */

const LOOKAHEAD_SECONDS = 0.25;
const TIMER_MS = 25;

const DRUM_VOICES = {
  kick: { kind: 'kick' },
  snare: { kind: 'noise', freq: 2200, decay: 0.16 },
  clap: { kind: 'noise', freq: 1600, decay: 0.18 },
  rim: { kind: 'noise', freq: 3200, decay: 0.05 },
  tom_low: { kind: 'tom', freq: 110 },
  tom_mid: { kind: 'tom', freq: 160 },
  tom_high: { kind: 'tom', freq: 220 },
  hihat_closed: { kind: 'noise', freq: 8000, decay: 0.05, highpass: true },
  hihat_open: { kind: 'noise', freq: 7000, decay: 0.32, highpass: true },
  ride: { kind: 'noise', freq: 6000, decay: 0.5, highpass: true },
  crash: { kind: 'noise', freq: 5200, decay: 1.2, highpass: true },
  shaker: { kind: 'noise', freq: 9000, decay: 0.08, highpass: true },
  tambourine: { kind: 'noise', freq: 6800, decay: 0.18, highpass: true },
  cowbell: { kind: 'tom', freq: 540 },
};

const NOTE_OFFSET = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };

function noteToFrequency(pitch) {
  const match = /^([A-G])([#b]?)(-?\d)$/.exec(String(pitch || ''));
  if (!match) return 440;
  const midi =
    (Number(match[3]) + 1) * 12 + NOTE_OFFSET[match[1]] + (match[2] === '#' ? 1 : match[2] === 'b' ? -1 : 0);
  return 440 * 2 ** ((midi - 69) / 12);
}

/** 只有鼓组走鼓件音色，定音鼓等有音高的打击乐仍按音高发声。 */
function isDrumKit(instrument) {
  return String(instrument || '').startsWith('drum_');
}

/**
 * 乐器音色参数（浏览器预览用）。
 * attack / decay / release 单位为秒，decay 是衰减到 sustain 的时间常数。
 */
function voiceSpec(instrument) {
  const id = String(instrument || '');
  if (id.startsWith('keys_piano'))
    return { type: 'triangle', attack: 0.004, decay: 1.6, sustain: 0.1, release: 0.45, cutoff: 7200, detune: 4, partial: 2, partialGain: 0.18 };
  if (id.startsWith('keys_epiano'))
    return { type: 'sine', attack: 0.006, decay: 1.8, sustain: 0.22, release: 0.5, cutoff: 5000, detune: 3, partial: 3, partialGain: 0.16 };
  if (id.startsWith('keys_organ'))
    return { type: 'sine', attack: 0.02, decay: 0.2, sustain: 0.85, release: 0.18, cutoff: 5000, partial: 2, partialGain: 0.35 };
  if (id.startsWith('keys_harpsichord'))
    return { type: 'sawtooth', attack: 0.003, decay: 0.9, sustain: 0.03, release: 0.2, cutoff: 5200, detune: 6 };
  if (id.startsWith('pluck_bass'))
    return { type: 'triangle', attack: 0.006, decay: 1.1, sustain: 0.25, release: 0.3, cutoff: 1800, detune: 3 };
  if (id.startsWith('pluck_'))
    return { type: 'sawtooth', attack: 0.004, decay: 1.3, sustain: 0.08, release: 0.4, cutoff: 4200, detune: 5 };
  if (id.startsWith('bowed_strings'))
    return { type: 'sawtooth', attack: 0.16, decay: 0.5, sustain: 0.72, release: 0.7, cutoff: 3600, detune: 9, vibrato: 12 };
  if (id.startsWith('bowed_'))
    return { type: 'sawtooth', attack: 0.12, decay: 0.45, sustain: 0.68, release: 0.6, cutoff: 3800, detune: 7, vibrato: 10 };
  if (id.startsWith('brass_'))
    return { type: 'square', attack: 0.05, decay: 0.4, sustain: 0.6, release: 0.35, cutoff: 3400, detune: 6, vibrato: 5 };
  if (id.startsWith('wood_flute'))
    return { type: 'sine', attack: 0.06, decay: 0.35, sustain: 0.72, release: 0.4, cutoff: 4600, vibrato: 5, noise: 0.02 };
  if (id.startsWith('wood_'))
    return { type: 'triangle', attack: 0.05, decay: 0.45, sustain: 0.65, release: 0.4, cutoff: 3200, noise: 0.015 };
  if (id.startsWith('synth_pad'))
    return { type: 'sawtooth', attack: 0.45, decay: 0.8, sustain: 0.78, release: 1.4, cutoff: 2400, detune: 10 };
  if (id.startsWith('synth_lead'))
    return { type: 'square', attack: 0.02, decay: 0.35, sustain: 0.55, release: 0.35, cutoff: 3800, detune: 6 };
  if (id.startsWith('synth_'))
    return { type: 'sawtooth', attack: 0.012, decay: 0.5, sustain: 0.45, release: 0.5, cutoff: 3000, detune: 6 };
  if (id.startsWith('perc_timpani'))
    return { type: 'sine', attack: 0.004, decay: 1.5, sustain: 0.05, release: 0.6, cutoff: 2200, partial: 1.5, partialGain: 0.25 };
  if (id.startsWith('perc_'))
    return { type: 'sine', attack: 0.002, decay: 0.8, sustain: 0.02, release: 0.35, cutoff: 6000 };
  return { type: 'triangle', attack: 0.01, decay: 0.8, sustain: 0.2, release: 0.45, cutoff: 4200 };
}

export class Transport {
  constructor({ getScore, onTick, onState, onProgress }) {
    this.getScore = getScore;
    this.onTick = onTick || (() => {});
    this.onState = onState || (() => {});
    this.onProgress = onProgress || (() => {});
    this.ctx = null;
    this.master = null;
    this.reverb = null;
    this.nodes = [];
    this.voices = [];
    this.queue = [];
    this.cursor = 0;
    this.raf = null;
    this.timer = null;
    this.state = 'idle';
    this.startTime = 0;
    this.startBeat = 0;
    this.stopBeat = Infinity;
  }

  get tempo() {
    return Math.max(1, this.getScore().settings.tempo);
  }

  get spb() {
    return 60 / this.tempo;
  }

  get currentBeat() {
    if (this.state === 'idle' || !this.ctx) return this.startBeat;
    return this.startBeat + (this.ctx.currentTime - this.startTime) / this.spb;
  }

  setState(state, message = '') {
    this.state = state;
    this.onState(state, message);
  }

  _context() {
    if (!this.ctx) {
      const Ctor = window.AudioContext || window.webkitAudioContext;
      this.ctx = new Ctor();
      this.master = this.ctx.createGain();
      this.master.gain.value = 0.72;
      const compressor = this.ctx.createDynamicsCompressor();
      compressor.threshold.value = -14;
      compressor.knee.value = 24;
      compressor.ratio.value = 3;
      compressor.attack.value = 0.006;
      compressor.release.value = 0.22;
      this.master.connect(compressor).connect(this.ctx.destination);
    }
    return this.ctx;
  }

  /** 按乐谱混响参数生成一条噪声衰减脉冲响应（左右微错位）。 */
  _reverbChain() {
    const settings = this.getScore().settings.reverb || {};
    if (!settings.enabled) return null;
    const mix = Math.max(0, Math.min(1, Number(settings.mix ?? 0.2)));
    if (mix <= 0.001) return null;
    const decay = Math.max(0.3, Math.min(6, Number(settings.decay ?? 2)));
    if (this.reverb && this.reverb.decay === decay) return this.reverb;
    const ctx = this.ctx;
    const seconds = Math.min(6, decay);
    const length = Math.max(1, Math.floor(ctx.sampleRate * seconds));
    const buffer = ctx.createBuffer(2, length, ctx.sampleRate);
    for (let channel = 0; channel < 2; channel += 1) {
      const data = buffer.getChannelData(channel);
      let damped = 0;
      let energy = 0;
      for (let index = 0; index < length; index += 1) {
        const progress = index / length;
        const noise = Math.random() * 2 - 1;
        damped += 0.32 * (noise - damped);
        const value = (noise * 0.3 + damped * 0.85) * Math.exp(-4.6 * progress);
        data[index] = value;
        energy += value * value;
      }
      const scale = energy > 0 ? 0.5 / Math.sqrt(energy) : 0;
      for (let index = 0; index < length; index += 1) data[index] *= scale;
    }
    const convolver = ctx.createConvolver();
    convolver.buffer = buffer;
    const wet = ctx.createGain();
    wet.gain.value = mix * 0.9;
    convolver.connect(wet).connect(this.master);
    this.reverb = { decay, input: convolver, output: wet };
    return this.reverb;
  }

  _trackChain(track) {
    const ctx = this.ctx;
    const gain = ctx.createGain();
    const db = Number(track.gain_db || 0);
    gain.gain.value = track.mute ? 0 : 10 ** (db / 20);
    const panner = ctx.createStereoPanner();
    panner.pan.value = Math.max(-1, Math.min(1, Number(track.pan || 0)));
    gain.connect(panner).connect(this.master);
    const reverb = this._reverbChain();
    const send = Math.max(0, Math.min(1, Number(track.reverb_send ?? 0.2)));
    if (reverb && send > 0.001) {
      const sendGain = ctx.createGain();
      sendGain.gain.value = send;
      panner.connect(sendGain).connect(reverb.input);
    }
    return gain;
  }

  _noiseBuffer(seconds = 1) {
    if (!this._noise) {
      const length = Math.floor(this.ctx.sampleRate * seconds);
      const buffer = this.ctx.createBuffer(1, length, this.ctx.sampleRate);
      const data = buffer.getChannelData(0);
      for (let index = 0; index < length; index += 1) data[index] = Math.random() * 2 - 1;
      this._noise = buffer;
    }
    return this._noise;
  }

  _scheduleDrum(when, key, velocity, destination) {
    const spec = DRUM_VOICES[key] || { kind: 'noise', freq: 2000, decay: 0.12 };
    const ctx = this.ctx;
    const level = Math.max(0.02, velocity / 127);
    if (spec.kind === 'kick' || spec.kind === 'tom') {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      const base = spec.freq || 120;
      osc.type = 'sine';
      osc.frequency.setValueAtTime(base * 2.2, when);
      osc.frequency.exponentialRampToValueAtTime(base * 0.55, when + 0.12);
      const tail = spec.kind === 'kick' ? 0.36 : 0.24;
      gain.gain.setValueAtTime(0.0001, when);
      gain.gain.exponentialRampToValueAtTime(level * 0.9, when + 0.004);
      gain.gain.exponentialRampToValueAtTime(0.0001, when + tail);
      osc.connect(gain).connect(destination);
      osc.start(when);
      osc.stop(when + tail + 0.05);
      this._track(osc, when + tail + 0.05);
      return;
    }
    const source = ctx.createBufferSource();
    source.buffer = this._noiseBuffer();
    const filter = ctx.createBiquadFilter();
    filter.type = spec.highpass ? 'highpass' : 'bandpass';
    filter.frequency.value = spec.freq || 2400;
    filter.Q.value = spec.highpass ? 0.7 : 0.9;
    const gain = ctx.createGain();
    const tail = spec.decay || 0.15;
    gain.gain.setValueAtTime(level * 0.7, when);
    gain.gain.exponentialRampToValueAtTime(0.0001, when + tail);
    source.connect(filter).connect(gain).connect(destination);
    source.start(when);
    source.stop(when + tail + 0.05);
    this._track(source, when + tail + 0.05);
  }

  _scheduleNote(when, note, spec, destination, noteSeconds, releaseSeconds) {
    const ctx = this.ctx;
    const velocity = Number(note.velocity || 96);
    const level = Math.max(0.02, Math.min(1, velocity / 127)) ** 1.25 * 0.5;
    const freq = noteToFrequency(note.pitch);
    const off = when + Math.max(0.05, noteSeconds);
    const release = Math.max(0.02, Math.min(6, Number(releaseSeconds) || spec.release || 0.4));
    const attack = Math.max(0.003, spec.attack || 0.01);
    const sustain = Math.max(0.0001, spec.sustain ?? 0.2);
    const decayTc = Math.max(0.05, (spec.decay || 0.6) / 3);
    const releaseTc = Math.max(0.04, release / 3);
    const stopAt = off + release * 1.6 + 0.1;

    const filter = ctx.createBiquadFilter();
    filter.type = 'lowpass';
    filter.frequency.value = (spec.cutoff || 4200) * (0.55 + 0.45 * (velocity / 127));
    filter.Q.value = 0.4;

    const env = ctx.createGain();
    env.gain.setValueAtTime(0.0001, when);
    env.gain.exponentialRampToValueAtTime(level, when + attack);
    env.gain.setTargetAtTime(level * sustain, when + attack, decayTc);
    env.gain.setTargetAtTime(0.0001, off, releaseTc);
    filter.connect(env).connect(destination);

    const detune = spec.detune || 0;
    const voices = detune > 0 ? [-detune, detune] : [0];
    for (const offset of voices) {
      const osc = ctx.createOscillator();
      osc.type = spec.type || 'triangle';
      osc.frequency.value = freq;
      if (offset) osc.detune.value = offset;
      const mix = offset ? 0.55 : 1;
      if (mix !== 1) {
        const oscGain = ctx.createGain();
        oscGain.gain.value = mix;
        osc.connect(oscGain).connect(filter);
      } else {
        osc.connect(filter);
      }
      osc.start(when);
      osc.stop(stopAt);
      this._track(osc, stopAt);
    }

    if (spec.partial) {
      const upper = ctx.createOscillator();
      const upperGain = ctx.createGain();
      upper.type = 'sine';
      upper.frequency.value = freq * spec.partial;
      upperGain.gain.setValueAtTime(level * (spec.partialGain || 0.18), when);
      upperGain.gain.setTargetAtTime(0.0001, when + attack, Math.max(0.08, decayTc * 0.7));
      upper.connect(upperGain).connect(destination);
      upper.start(when);
      upper.stop(off + 0.1);
      this._track(upper, off + 0.1);
    }

    if (spec.noise) {
      const source = ctx.createBufferSource();
      source.buffer = this._noiseBuffer();
      const noiseGain = ctx.createGain();
      noiseGain.gain.setValueAtTime(level * spec.noise, when);
      noiseGain.gain.setTargetAtTime(0.0001, off, releaseTc);
      source.connect(noiseGain).connect(destination);
      source.start(when);
      source.stop(stopAt);
      this._track(source, stopAt);
    }

    if (spec.vibrato) {
      const lfo = ctx.createOscillator();
      const lfoGain = ctx.createGain();
      lfo.frequency.value = 5.2;
      lfoGain.gain.value = spec.vibrato;
      lfo.connect(lfoGain).connect(filter.detune || filter.frequency);
      lfo.start(when + 0.12);
      lfo.stop(stopAt);
      this._track(lfo, stopAt);
    }
  }

  _track(node, endsAt) {
    this.nodes.push({ node, endsAt });
  }

  /** 结束发声：先快速淡出再停节点，避免"啪"的爆音。 */
  _clearNodes(fade = 0.02) {
    const nodes = this.nodes;
    this.nodes = [];
    if (fade > 0 && this.master && this.ctx) {
      const now = this.ctx.currentTime;
      this.master.gain.cancelScheduledValues(now);
      this.master.gain.setValueAtTime(Math.max(0.0001, this.master.gain.value), now);
      this.master.gain.linearRampToValueAtTime(0.0001, now + fade);
    }
    const kill = () => {
      for (const item of nodes) {
        try {
          item.node.stop();
        } catch (error) {
          /* 已停止的节点忽略 */
        }
      }
    };
    if (fade > 0) setTimeout(kill, fade * 1000 + 10);
    else kill();
  }

  _pruneNodes(now) {
    this.nodes = this.nodes.filter((item) => {
      if (item.endsAt > now) return true;
      try {
        item.node.stop();
      } catch (error) {
        /* 已停止的节点忽略 */
      }
      return false;
    });
  }

  _buildQueue(fromBeat) {
    const score = this.getScore();
    const soloed = (score.tracks || []).filter((track) => track.solo);
    const queue = [];
    for (const track of score.tracks || []) {
      if (soloed.length && !track.solo) continue;
      if (track.mute) continue;
      const notes = track.notes || [];
      for (const note of notes) {
        const beat = Number(note.start) || 0;
        const duration = Math.max(0.06, Number(note.duration) || 0.5);
        if (beat + duration < fromBeat) continue;
        queue.push({ beat, duration, note, track });
      }
    }
    queue.sort((left, right) => left.beat - right.beat);
    return queue;
  }

  _schedule(fromBeat) {
    const ctx = this._context();
    this._clearNodes();
    this._releaseChains();
    const score = this.getScore();
    const spb = this.spb;
    const start = ctx.currentTime + 0.06;
    this.master.gain.cancelScheduledValues(ctx.currentTime);
    this.master.gain.setValueAtTime(0.72, start);
    this.startTime = start;
    this.startBeat = fromBeat;
    this.queue = this._buildQueue(fromBeat);
    this.cursor = 0;
    this.chains = new Map();
    const endBeat = this._endBeat(score);
    const tailSeconds = this._tailSeconds(score);
    this.stopBeat = endBeat + tailSeconds / spb;

    clearInterval(this.timer);
    this.timer = setInterval(() => this._pump(), TIMER_MS);
    this.setState('playing');
    this._startTick();
    this._pump();
  }

  _releaseChains(chains = this.chains) {
    if (!chains) return;
    for (const gain of chains.values()) {
      try {
        gain.disconnect();
      } catch (error) {
        /* 已断开忽略 */
      }
    }
    if (chains === this.chains) this.chains = null;
  }

  _pump() {
    if (this.state !== 'playing' || !this.ctx) return;
    const ctx = this.ctx;
    const spb = this.spb;
    const horizon = this.currentBeat + LOOKAHEAD_SECONDS / spb;
    while (this.cursor < this.queue.length && this.queue[this.cursor].beat <= horizon) {
      const item = this.queue[this.cursor];
      this.cursor += 1;
      const when = this.startTime + (item.beat - this.startBeat) * spb;
      if (when < ctx.currentTime - 0.05) continue;
      const delay = Math.max(0, when - ctx.currentTime);
      const at = ctx.currentTime + delay;
      const chain = this._chainFor(item.track);
      if (isDrumKit(item.track.instrument)) {
        this._scheduleDrum(at, item.note.pitch, Number(item.note.velocity || 96), chain);
      } else {
        this._scheduleNote(
          at,
          item.note,
          this._specFor(item.track.instrument),
          chain,
          item.duration * spb,
          this._releaseFor(item.track),
        );
      }
    }
    this._pruneNodes(ctx.currentTime);
    if (this.currentBeat > this.stopBeat) this.stop();
  }

  _chainFor(track) {
    if (!this.chains) this.chains = new Map();
    const key = track.id || track.name || track.instrument;
    if (!this.chains.has(key)) this.chains.set(key, this._trackChain(track));
    return this.chains.get(key);
  }

  _specFor(instrument) {
    if (!this.specs) this.specs = new Map();
    const key = String(instrument || '');
    if (!this.specs.has(key)) this.specs.set(key, voiceSpec(key));
    return this.specs.get(key);
  }

  /** 轨道释音：踩下延音踏板时取踏板释音，否则取轨道配置/乐器默认。 */
  _releaseFor(track) {
    const configured = track.pedal ? Number(track.pedal_release) : Number(track.release);
    const fallback = this._specFor(track.instrument).release || 0.4;
    return Math.max(0.02, Math.min(6, configured > 0 ? configured : fallback));
  }

  /** 结尾留出的时间：最长释音 + 混响衰减，避免最后一个和弦被掐断。 */
  _tailSeconds(score) {
    let release = 0.4;
    for (const track of score.tracks || []) {
      if (track.mute) continue;
      release = Math.max(release, this._releaseFor(track) * 1.6);
    }
    const reverb = score.settings.reverb || {};
    const decay = reverb.enabled ? Math.min(4, Number(reverb.decay ?? 2)) : 0;
    return release + decay + 0.15;
  }

  _endBeat(score) {
    const bpb = score.settings.time_signature?.[0] || 4;
    let end = (Number(score.settings.bars) || 0) * bpb;
    for (const track of score.tracks || []) {
      for (const note of track.notes || []) {
        end = Math.max(end, (Number(note.start) || 0) + (Number(note.duration) || 0));
      }
    }
    return end;
  }

  async play() {
    const ctx = this._context();
    if (ctx.state === 'suspended') await ctx.resume();
    this._schedule(this.startBeat > 0 ? this.startBeat : 0);
  }

  pause() {
    if (this.state !== 'playing') return;
    this.startBeat = this.currentBeat;
    this._clearNodes();
    clearInterval(this.timer);
    cancelAnimationFrame(this.raf);
    this.setState('paused');
  }

  stop() {
    const chains = this.chains;
    this.chains = null;
    this._clearNodes(0.03);
    if (chains) setTimeout(() => this._releaseChains(chains), 60);
    clearInterval(this.timer);
    cancelAnimationFrame(this.raf);
    this.startBeat = 0;
    this.queue = [];
    this.cursor = 0;
    this.setState('idle');
    this.onTick(0);
    this.onProgress(0);
  }

  async toggle() {
    if (this.state === 'playing') this.pause();
    else await this.play();
  }

  seekToBeat(beat) {
    this.startBeat = Math.max(0, Number(beat) || 0);
    if (this.state === 'playing') this._schedule(this.startBeat);
    else this.onTick(this.startBeat);
  }

  invalidate() {
    /* 实时合成无需缓存，保留接口以兼容调用方 */
  }

  _startTick() {
    cancelAnimationFrame(this.raf);
    const tick = () => {
      if (this.state !== 'playing') return;
      this.onTick(this.currentBeat);
      this.raf = requestAnimationFrame(tick);
    };
    this.raf = requestAnimationFrame(tick);
  }
}
