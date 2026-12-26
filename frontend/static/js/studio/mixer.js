/** 轨道列表与属性检查器。 */
import { fillSelect, getInstrument } from './instruments.js';

export class Mixer {
  constructor({ listEl, onSelect, onAdd, onToggleMute, onToggleSolo, onInspectorChange }) {
    this.listEl = listEl;
    this.onSelect = onSelect;
    this.onAdd = onAdd;
    this.onToggleMute = onToggleMute;
    this.onToggleSolo = onToggleSolo;
    this.onInspectorChange = onInspectorChange;
    this.bindInspector();
  }

  render(score, activeTrackId) {
    this.listEl.replaceChildren();
    score.tracks.forEach((track) => {
      const item = document.createElement('div');
      item.className = 'track-item';
      item.setAttribute('role', 'option');
      item.setAttribute('aria-selected', String(track.id === activeTrackId));
      item.tabIndex = 0;

      const info = document.createElement('div');
      const name = document.createElement('div');
      name.className = 'track-item__name';
      name.textContent = track.name;
      const sub = document.createElement('div');
      sub.className = 'track-item__sub';
      const instrument = getInstrument(track.instrument);
      sub.textContent = `${instrument ? instrument.name : track.instrument} · ${track.notes.length} 音`;
      info.append(name, sub);

      const controls = document.createElement('div');
      controls.className = 'track-item__controls';
      const mute = document.createElement('button');
      mute.type = 'button';
      mute.textContent = 'M';
      mute.title = '静音';
      mute.setAttribute('aria-pressed', String(Boolean(track.mute)));
      mute.addEventListener('click', (event) => {
        event.stopPropagation();
        this.onToggleMute(track.id);
      });
      const solo = document.createElement('button');
      solo.type = 'button';
      solo.textContent = 'S';
      solo.title = '独奏';
      solo.setAttribute('aria-pressed', String(Boolean(track.solo)));
      solo.addEventListener('click', (event) => {
        event.stopPropagation();
        this.onToggleSolo(track.id);
      });
      controls.append(mute, solo);

      item.append(info, controls);
      item.addEventListener('click', () => this.onSelect(track.id));
      item.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          this.onSelect(track.id);
        }
      });
      this.listEl.append(item);
    });

    const add = document.createElement('button');
    add.className = 'btn btn--sm btn--block';
    add.type = 'button';
    add.textContent = '+ 添加轨道';
    add.style.margin = '12px';
    add.addEventListener('click', this.onAdd);
    this.listEl.append(add);
  }

  bindInspector() {
    this.instrument = document.getElementById('trackInstrument');
    this.gain = document.getElementById('trackGain');
    this.pan = document.getElementById('trackPan');
    this.reverb = document.getElementById('trackReverb');
    this.release = document.getElementById('trackRelease');
    this.pedal = document.getElementById('trackPedal');
    this.pedalRelease = document.getElementById('trackPedalRelease');
    this.gainValue = document.getElementById('gainValue');
    this.panValue = document.getElementById('panValue');
    this.reverbValue = document.getElementById('reverbValue');
    this.releaseValue = document.getElementById('releaseValue');
    this.pedalReleaseValue = document.getElementById('pedalReleaseValue');

    const notify = () => this.onInspectorChange();
    this.instrument.addEventListener('change', () => {
      const instrument = getInstrument(this.instrument.value);
      if (instrument) {
        this.release.value = instrument.release ?? 0.35;
        this.pedalRelease.value = instrument.pedal?.release ?? 4;
        this.pedal.checked = false;
      }
      this.syncReleaseLabels();
      notify();
    });
    this.gain.addEventListener('input', () => {
      this.gainValue.textContent = `${this.gain.value} dB`;
      notify();
    });
    this.pan.addEventListener('input', () => {
      this.panValue.textContent = Number(this.pan.value).toFixed(2);
      notify();
    });
    this.reverb.addEventListener('input', () => {
      this.reverbValue.textContent = Number(this.reverb.value).toFixed(2);
      notify();
    });
    this.release.addEventListener('input', () => {
      this.syncReleaseLabels();
      notify();
    });
    this.pedal.addEventListener('change', () => {
      this.syncReleaseLabels();
      notify();
    });
    this.pedalRelease.addEventListener('input', () => {
      this.syncReleaseLabels();
      notify();
    });
  }

  syncReleaseLabels() {
    this.releaseValue.textContent = `${Number(this.release.value).toFixed(2)} s`;
    this.pedalReleaseValue.textContent = `${Number(this.pedalRelease.value).toFixed(1)} s`;
    this.pedalRelease.disabled = !this.pedal.checked || this.pedal.disabled;
  }

  syncInspector(score, track) {
    if (!track) return;
    fillSelect(this.instrument, track.instrument);
    this.gain.value = track.gain_db;
    this.pan.value = track.pan;
    this.reverb.value = track.reverb_send;
    this.release.value = track.release ?? 0.35;
    this.pedal.checked = Boolean(track.pedal);
    this.pedalRelease.value = track.pedal_release ?? 4;
    const instrument = getInstrument(track.instrument);
    const supportsPedal = Boolean(instrument && instrument.pedal && instrument.pedal.supported);
    this.pedal.disabled = !supportsPedal;
    this.pedal.title = supportsPedal ? '' : '该乐器没有延音踏板';
    this.gainValue.textContent = `${track.gain_db} dB`;
    this.panValue.textContent = Number(track.pan).toFixed(2);
    this.reverbValue.textContent = Number(track.reverb_send).toFixed(2);
    this.syncReleaseLabels();
  }

  applyInspector(track) {
    track.instrument = this.instrument.value;
    track.gain_db = Number(this.gain.value);
    track.pan = Number(this.pan.value);
    track.reverb_send = Number(this.reverb.value);
    track.release = Number(this.release.value);
    track.pedal = this.pedal.checked && !this.pedal.disabled;
    track.pedal_release = Number(this.pedalRelease.value);
  }
}
