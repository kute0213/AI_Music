/** 编曲台入口：装配模型、卷帘、混音、传输与保存。 */
import { api, pollRender } from '../api/client.js';
import { toast, toastError } from '../core/toast.js';
import { bindModalClose, closeModal, openModal } from '../core/ui.js';
import { History } from './history.js';
import { loadInstruments, preview } from './instruments.js';
import { bindKeyboard } from './keyboard.js';
import { Mixer } from './mixer.js';
import {
  DRUM_KIT, beatsPerBar, cloneScore, createEmptyScore, durationSeconds,
  findTrack, isDrumTrack, lastBeat, midiToName, nameToMidi, normalizeScore, totalBeats,
} from './model.js';
import { PianoRoll } from './pianoroll.js';
import { Transport } from './transport.js';

const KEYS = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];

const state = {
  score: null,
  version: 1,
  projectId: null,
  activeTrackId: null,
  dirty: false,
  saving: false,
  autosaveTimer: null,
  clipboard: [],
  selection: new Set(),
};

let pianoroll;
let mixer;
let transport;
let history;
let lastPlayhead = -1;

function activeTrack() {
  return findTrack(state.score, state.activeTrackId);
}

function syncSettingsInputs() {
  document.getElementById('settingTempo').value = state.score.settings.tempo;
  document.getElementById('settingBars').value = state.score.settings.bars;
  document.getElementById('settingKey').value = state.score.settings.key;
  document.getElementById('settingMode').value = state.score.settings.mode;
  document.getElementById('tempoDisplay').textContent =
    `${state.score.settings.tempo} BPM · ${state.score.settings.time_signature.join('/')}`;
}

function updateSelectionInfo() {
  const node = document.getElementById('selectionInfo');
  const track = activeTrack();
  if (!track || !state.selection.size) {
    node.textContent = '未选中音符';
    return;
  }
  const firstIndex = Array.from(state.selection)[0];
  const note = track.notes[firstIndex];
  if (!note) {
    node.textContent = `已选 ${state.selection.size} 个音符`;
    return;
  }
  node.textContent = `已选 ${state.selection.size} 个 · ${note.pitch} @ ${note.start.toFixed(2)} 拍 · 力度 ${note.velocity}`;
}

function setDirty() {
  state.dirty = true;
  document.getElementById('saveState').textContent = '未保存';
  transport.invalidate();
  clearTimeout(state.autosaveTimer);
  state.autosaveTimer = setTimeout(() => save(true), 30000);
}

function commit(reason = 'edit') {
  if (!history.commit(state.score)) {
    pianoroll.render();
    return;
  }
  setDirty();
  mixer.render(state.score, state.activeTrackId);
  pianoroll.render();
  updateSelectionInfo();
}

function applyScore(score) {
  state.score = normalizeScore(score);
  if (!findTrack(state.score, state.activeTrackId)) {
    state.activeTrackId = state.score.tracks[0].id;
  }
  pianoroll.setScore(state.score);
  pianoroll.setTrack(activeTrack());
  mixer.render(state.score, state.activeTrackId);
  mixer.syncInspector(state.score, activeTrack());
  syncSettingsInputs();
  updateSelectionInfo();
}

function setActiveTrack(trackId) {
  state.activeTrackId = trackId;
  pianoroll.setTrack(activeTrack());
  mixer.render(state.score, trackId);
  mixer.syncInspector(state.score, activeTrack());
  state.selection = new Set();
  updateSelectionInfo();
}

function undo() {
  const previous = history.undo();
  if (!previous) return;
  applyScore(previous);
  state.dirty = true;
  document.getElementById('saveState').textContent = '未保存';
}

function redo() {
  const next = history.redo();
  if (!next) return;
  applyScore(next);
  state.dirty = true;
  document.getElementById('saveState').textContent = '未保存';
}

async function save(silent = false) {
  if (state.saving || !state.projectId) return;
  state.saving = true;
  document.getElementById('saveState').textContent = '保存中…';
  try {
    const data = await api.put(`/projects/${state.projectId}`, {
      version: state.version,
      title: document.getElementById('projectTitle').value.trim() || '未命名项目',
      score: state.score,
    });
    state.version = data.version;
    state.dirty = false;
    document.getElementById('saveState').textContent = `已保存 v${data.version}`;
    if (!silent) toast('已保存', 'success');
    if (data.warnings && data.warnings.length) toast(data.warnings[0]);
  } catch (error) {
    document.getElementById('saveState').textContent = '保存失败';
    toastError(error);
  } finally {
    state.saving = false;
  }
}

function addTrack() {
  const id = `trk_${Date.now().toString(36)}`;
  state.score.tracks.push({
    id,
    name: `轨道 ${state.score.tracks.length + 1}`,
    instrument: 'keys_piano_grand',
    gain_db: -6,
    pan: 0,
    mute: false,
    solo: false,
    reverb_send: 0.2,
    octave_shift: 0,
    release: 0.35,
    pedal: false,
    pedal_release: 4.0,
    notes: [],
  });
  setActiveTrack(id);
  commit('track-add');
  toast('已添加轨道');
}

function deleteSelection() {
  const track = activeTrack();
  if (!track || !state.selection.size) return;
  const indexes = Array.from(state.selection).sort((a, b) => b - a);
  indexes.forEach((index) => track.notes.splice(index, 1));
  state.selection = new Set();
  updateSelectionInfo();
  commit('delete');
}

function copySelection() {
  const track = activeTrack();
  if (!track || !state.selection.size) return;
  state.clipboard = Array.from(state.selection).map((index) => ({ ...track.notes[index] }));
  toast(`已复制 ${state.clipboard.length} 个音符`);
}

function pasteClipboard() {
  if (!state.clipboard.length) return;
  const track = activeTrack();
  const anchor = Math.min(...state.clipboard.map((note) => note.start));
  const target = Math.max(0, Math.round(pianoroll.playhead / pianoroll.snap) * pianoroll.snap);
  const offset = target - anchor;
  state.clipboard.forEach((note) => {
    track.notes.push({
      ...note,
      start: Math.max(0, note.start + offset),
    });
  });
  commit('paste');
}

function quantize() {
  const track = activeTrack();
  if (!track || !state.selection.size) return;
  state.selection.forEach((index) => {
    const note = track.notes[index];
    if (!note) return;
    note.start = Math.round(note.start / pianoroll.snap) * pianoroll.snap;
  });
  commit('quantize');
}

function nudge(deltaBeat, deltaRow) {
  const track = activeTrack();
  if (!track || !state.selection.size) return;
  state.selection.forEach((index) => {
    const note = track.notes[index];
    if (!note) return;
    note.start = Math.max(0, note.start + deltaBeat * pianoroll.snap);
    if (deltaRow) {
      const midi = nameToMidi(note.pitch);
      if (midi !== null) note.pitch = midiToName(midi + deltaRow);
    }
  });
  commit('nudge');
}

function zoom(direction) {
  const select = document.getElementById('zoomSelect');
  const options = ['0.5', '1', '2', '4'];
  const current = options.indexOf(select.value);
  const next = Math.max(0, Math.min(options.length - 1, current + direction));
  select.value = options[next];
  pianoroll.setZoom(Number(options[next]));
}

function selectAll() {
  const track = activeTrack();
  if (!track) return;
  state.selection = new Set(track.notes.map((_note, index) => index));
  pianoroll.setSelection(state.selection);
  updateSelectionInfo();
}

function fillKeySelect() {
  const select = document.getElementById('settingKey');
  select.replaceChildren(...KEYS.map((key) => {
    const option = document.createElement('option');
    option.value = key;
    option.textContent = key;
    return option;
  }));
}

function bindSettings() {
  document.getElementById('settingTempo').addEventListener('change', (event) => {
    state.score.settings.tempo = Math.max(30, Math.min(240, Number(event.target.value) || 96));
    syncSettingsInputs();
    commit('tempo');
  });
  document.getElementById('settingBars').addEventListener('change', (event) => {
    state.score.settings.bars = Math.max(1, Math.min(128, Number(event.target.value) || 16));
    syncSettingsInputs();
    pianoroll.layout();
    commit('bars');
  });
  document.getElementById('settingKey').addEventListener('change', (event) => {
    state.score.settings.key = event.target.value;
    commit('key');
  });
  document.getElementById('settingMode').addEventListener('change', (event) => {
    state.score.settings.mode = event.target.value;
    commit('mode');
  });
}

function bindTransport() {
  document.getElementById('playBtn').addEventListener('click', async () => {
    try {
      await transport.toggle();
    } catch (error) {
      toastError(error);
    }
  });
  document.getElementById('stopBtn').addEventListener('click', () => transport.stop());
  document.getElementById('rewindBtn').addEventListener('click', () => {
    transport.seekToBeat(0);
    pianoroll.setPlayhead(0);
  });
  document.getElementById('zoomSelect').addEventListener('change', (event) => {
    pianoroll.setZoom(Number(event.target.value));
  });
  document.getElementById('snapSelect').addEventListener('change', (event) => {
    pianoroll.setSnap(Number(event.target.value));
  });
  document.getElementById('metronomeToggle').addEventListener('change', (event) => {
    state.score.settings.metronome = event.target.checked;
    transport.invalidate();
    setDirty();
  });
}

function bindExport() {
  document.getElementById('exportBtn').addEventListener('click', () => openModal('exportModal'));
  document.getElementById('exportStartBtn').addEventListener('click', async () => {
    const button = document.getElementById('exportStartBtn');
    const status = document.getElementById('exportStatus');
    const progress = document.getElementById('exportProgress');
    button.disabled = true;
    try {
      await save(true);
      status.textContent = '正在创建渲染任务…';
      const job = await api.post('/renders', {
        project_id: state.projectId,
        format: document.getElementById('exportFormat').value,
        sample_rate: Number(document.getElementById('exportSampleRate').value),
        include_metronome: document.getElementById('exportMetronome').checked,
      });
      const done = await pollRender(job.job_id, (task) => {
        progress.style.width = `${task.progress}%`;
        status.textContent = `渲染中 ${task.progress}%`;
      });
      progress.style.width = '100%';
      status.textContent = `完成：${done.duration_sec.toFixed(1)} 秒 · ${(done.file_size / 1024 / 1024).toFixed(2)} MB`;
      const link = document.createElement('a');
      link.className = 'btn btn--sm btn--primary';
      link.href = done.url;
      link.download = '';
      link.textContent = '下载文件';
      link.style.marginLeft = '8px';
      status.append(link);
      toast('导出完成', 'success');
    } catch (error) {
      status.textContent = error.message || '导出失败';
      toastError(error);
    } finally {
      button.disabled = false;
    }
  });
}

async function loadProject() {
  const params = new URLSearchParams(window.location.search);
  let projectId = Number(params.get('id') || 0);
  if (!projectId) {
    const created = await api.post('/projects', { title: '未命名项目' });
    projectId = created.project.id;
    window.history.replaceState({}, '', `/studio?id=${projectId}`);
  }
  const data = await api.get(`/projects/${projectId}`);
  state.projectId = projectId;
  state.version = data.project.version;
  state.score = normalizeScore(data.project.score);
  state.activeTrackId = state.score.tracks[0].id;
  document.getElementById('projectTitle').value = data.project.title;
  document.getElementById('saveState').textContent = `已保存 v${state.version}`;
}

async function main() {

  await loadInstruments();
  fillKeySelect();
  bindModalClose();

  await loadProject();

  state.selection = new Set();
  history = new History(50);
  history.reset(state.score);

  pianoroll = new PianoRoll({
    canvas: document.getElementById('rollCanvas'),
    ruler: document.getElementById('rulerCanvas'),
    velocity: document.getElementById('velocityCanvas'),
    scrollEl: document.getElementById('rollScroll'),
    onChange: (reason) => {
      state.selection = new Set(pianoroll.getSelection());
      commit(reason);
      updateSelectionInfo();
    },
    onSelect: (selection) => {
      state.selection = new Set(selection);
      updateSelectionInfo();
    },
    onPreview: (pitch) => preview(activeTrack().instrument, typeof pitch === 'string' ? pitch : 'C4'),
  });

  mixer = new Mixer({
    listEl: document.getElementById('trackList'),
    onSelect: (trackId) => setActiveTrack(trackId),
    onAdd: addTrack,
    onToggleMute: (trackId) => {
      const track = findTrack(state.score, trackId);
      track.mute = !track.mute;
      commit('mute');
    },
    onToggleSolo: (trackId) => {
      const track = findTrack(state.score, trackId);
      track.solo = !track.solo;
      commit('solo');
    },
    onInspectorChange: () => {
      const track = activeTrack();
      if (!track) return;
      const previousInstrument = track.instrument;
      mixer.applyInspector(track);
      if (previousInstrument !== track.instrument) {
        if (isDrumTrack(track)) {
          track.notes = [];
          toast('已切换到鼓组，原有音符已清空');
        }
        pianoroll.setTrack(track);
      } else {
        pianoroll.render();
      }
      commit('inspector');
    },
  });

  transport = new Transport({
    getScore: () => state.score,
    onTick: (beat) => {
      if (Math.abs(beat - lastPlayhead) < 0.02) return;
      lastPlayhead = beat;
      pianoroll.setPlayhead(beat);
      pianoroll.followPlayhead(beat);
      const total = durationSeconds(state.score);
      document.getElementById('transportTime').textContent =
        `${formatClock(beat * 60 / state.score.settings.tempo)} / ${formatClock(total)}`;
    },
    onState: (status, message) => {
      const playButton = document.getElementById('playBtn');
      playButton.textContent = status === 'playing' ? '❚❚' : '▶';
      document.getElementById('renderState').textContent =
        status === 'rendering' ? (message || '渲染中…') : '';
      if (status === 'idle') document.getElementById('renderProgress').style.width = '0';
    },
    onProgress: (value) => {
      document.getElementById('renderProgress').style.width = `${value}%`;
    },
  });

  applyScore(state.score);
  bindSettings();
  bindTransport();
  bindExport();

  document.getElementById('saveBtn').addEventListener('click', () => save(false));
  document.getElementById('undoBtn').addEventListener('click', undo);
  document.getElementById('redoBtn').addEventListener('click', redo);
  document.getElementById('addTrackBtn').addEventListener('click', addTrack);
  document.getElementById('aiBtn').addEventListener('click', () => {
    const target = state.projectId ? `/ai?project=${state.projectId}` : '/ai';
    if (window.__spaNavigate) window.__spaNavigate(target);
    else window.location.assign(target);
  });
  document.getElementById('projectTitle').addEventListener('change', () => setDirty());
  document.getElementById('closeInspector').addEventListener('click', () => {
    document.getElementById('inspector').classList.remove('is-open');
  });

  bindKeyboard({
    onTogglePlay: () => transport.toggle().catch(toastError),
    onRewind: () => {
      transport.seekToBeat(0);
      pianoroll.setPlayhead(0);
    },
    onDelete: deleteSelection,
    onUndo: undo,
    onRedo: redo,
    onSave: () => save(false),
    onSelectAll: selectAll,
    onCopy: copySelection,
    onPaste: pasteClipboard,
    onQuantize: quantize,
    onMute: () => {
      const track = activeTrack();
      track.mute = !track.mute;
      commit('mute');
    },
    onSnap: (value) => {
      document.getElementById('snapSelect').value = String(value);
      pianoroll.setSnap(Number(value));
    },
    onZoom: (direction) => zoom(direction),
    onNudge: (deltaBeat, deltaRow) => nudge(deltaBeat, deltaRow),
  });

  window.addEventListener('beforeunload', (event) => {
    if (state.dirty) {
      event.preventDefault();
      event.returnValue = '';
    }
  });

  document.getElementById('transportTime').textContent = `00:00.0 / ${formatClock(durationSeconds(state.score))}`;
}

function formatClock(seconds) {
  const total = Math.max(0, Number(seconds) || 0);
  const minutes = Math.floor(total / 60);
  const rest = total - minutes * 60;
  return `${String(minutes).padStart(2, '0')}:${rest.toFixed(1).padStart(4, '0')}`;
}

window.__pageCleanup = () => {
  clearTimeout(state.autosaveTimer);
  try {
    transport.stop();
  } catch (error) {
    /* 编辑器尚未初始化完成 */
  }
  if (state.dirty && state.projectId && !state.saving) {
    const titleNode = document.getElementById('projectTitle');
    const title = titleNode ? titleNode.value.trim() || '未命名项目' : '未命名项目';
    void api
      .put(`/projects/${state.projectId}`, { version: state.version, title, score: state.score })
      .catch(() => {});
  }
};

main();
