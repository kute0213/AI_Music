/** 钢琴卷帘：Canvas 渲染与指针交互。 */
import {
  DRUM_LABELS, DRUM_ORDER, beatsPerBar, isBlackKey, isDrumTrack,
  pitchToRow, rowToPitch, totalBeats,
} from './model.js';

const ROW_H = 14;
const KEY_W = 48;
const RULER_H = 26;

export class PianoRoll {
  constructor({ canvas, ruler, velocity, scrollEl, onChange, onSelect, onPreview }) {
    this.canvas = canvas;
    this.ruler = ruler;
    this.velocity = velocity;
    this.scrollEl = scrollEl;
    this.onChange = onChange || (() => {});
    this.onSelect = onSelect || (() => {});
    this.onPreview = onPreview || (() => {});

    this.ctx = canvas.getContext('2d');
    this.rulerCtx = ruler.getContext('2d');
    this.velocityCtx = velocity.getContext('2d');
    this.dpr = Math.min(2, window.devicePixelRatio || 1);

    this.score = null;
    this.track = null;
    this.zoom = 1;
    this.snap = 0.5;
    this.selection = new Set();
    this.playhead = 0;
    this.drag = null;
    this.marquee = null;

    this._bind();
    this._observeResize();
  }

  setScore(score) {
    this.score = score;
    this.selection = new Set();
    this.layout();
  }

  setTrack(track) {
    this.track = track;
    this.selection = new Set();
    this.layout();
  }

  setZoom(zoom) {
    this.zoom = zoom;
    this.layout();
  }

  setSnap(snap) {
    this.snap = snap;
  }

  setPlayhead(beat) {
    this.playhead = beat;
    this.render();
  }

  /** 播放时自动横向跟随播放头。 */
  followPlayhead(beat) {
    if (!this.scrollEl) return;
    const x = this.beatToX(beat);
    const view = this.scrollEl;
    const margin = Math.max(40, view.clientWidth * 0.15);
    if (x > view.scrollLeft + view.clientWidth - margin) {
      view.scrollLeft = Math.max(0, x - view.clientWidth * 0.4);
    } else if (x < view.scrollLeft) {
      view.scrollLeft = Math.max(0, x - margin);
    }
  }

  setSelection(selection) {
    this.selection = selection instanceof Set ? selection : new Set(selection);
    this.render();
    this.onSelect(this.selection);
  }

  getSelection() {
    return this.selection;
  }

  get pxPerBeat() {
    return 48 * this.zoom;
  }

  get rows() {
    return isDrumTrack(this.track) ? DRUM_ORDER.length : 88;
  }

  get isDrum() {
    return isDrumTrack(this.track);
  }

  beatToX(beat) {
    return KEY_W + beat * this.pxPerBeat;
  }

  xToBeat(x) {
    return Math.max(0, (x - KEY_W) / this.pxPerBeat);
  }

  rowAt(y) {
    return Math.max(0, Math.min(this.rows - 1, Math.floor(y / ROW_H)));
  }

  layout() {
    if (!this.score || !this.track) return;
    const beats = Math.max(totalBeats(this.score), 8);
    const width = Math.ceil(KEY_W + beats * this.pxPerBeat + 160);
    const height = this.rows * ROW_H;
    const dpr = this.dpr;

    this.canvas.style.width = `${width}px`;
    this.canvas.style.height = `${height}px`;
    this.canvas.width = Math.floor(width * dpr);
    this.canvas.height = Math.floor(height * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    this._resizeAux();
    this.render();
  }

  _resizeAux() {
    const width = Math.max(320, this.scrollEl.clientWidth);
    const dpr = this.dpr;
    this.ruler.style.width = `${width}px`;
    this.ruler.style.height = `${RULER_H}px`;
    this.ruler.width = Math.floor(width * dpr);
    this.ruler.height = Math.floor(RULER_H * dpr);
    this.rulerCtx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const velHeight = this.velocity.clientHeight || 88;
    this.velocity.style.width = `${width}px`;
    this.velocity.height = Math.floor(velHeight * dpr);
    this.velocityCtx.setTransform(1, 0, 0, 1, 0, 0);
    this.velocityCtx.scale(dpr, dpr);
  }

  _observeResize() {
    if (typeof ResizeObserver !== 'undefined') {
      const observer = new ResizeObserver(() => {
        this._resizeAux();
        this.render();
      });
      observer.observe(this.scrollEl);
    }
    this.scrollEl.addEventListener('scroll', () => {
      this.renderRuler();
      this.renderVelocity();
    });
  }

  render() {
    if (!this.score || !this.track) return;
    const ctx = this.ctx;
    const width = this.canvas.width / this.dpr;
    const height = this.rows * ROW_H;

    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, width, height);

    this._drawRows();
    this._drawGrid();
    this._drawKeyStrip();
    this._drawNotes();
    this._drawMarquee();
    this._drawPlayhead();

    this.renderRuler();
    this.renderVelocity();
  }

  _drawRows() {
    const ctx = this.ctx;
    const width = this.canvas.width / this.dpr;
    for (let row = 0; row < this.rows; row += 1) {
      const y = row * ROW_H;
      if (this.isDrum) {
        ctx.fillStyle = row % 2 === 0 ? '#ffffff' : '#f5f5f4';
        ctx.fillRect(KEY_W, y, width - KEY_W, ROW_H);
        continue;
      }
      const midi = 108 - row;
      ctx.fillStyle = isBlackKey(midi) ? '#f5f5f4' : '#ffffff';
      ctx.fillRect(KEY_W, y, width - KEY_W, ROW_H);
      ctx.strokeStyle = '#ededec';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(KEY_W, y + ROW_H - 0.5);
      ctx.lineTo(width, y + ROW_H - 0.5);
      ctx.stroke();
    }
  }

  _drawGrid() {
    if (!this.score) return;
    const ctx = this.ctx;
    const height = this.rows * ROW_H;
    const width = this.canvas.width / this.dpr;
    const bpb = beatsPerBar(this.score.settings);
    const beats = Math.ceil(totalBeats(this.score)) + 4;

    for (let beat = 0; beat <= beats; beat += 0.25) {
      const x = this.beatToX(beat);
      if (x < KEY_W || x > width) continue;
      const isBar = Math.abs(beat % bpb) < 1e-6;
      const isBeat = Math.abs(beat % 1) < 1e-6;
      if (!isBeat && this.zoom < 1) continue;
      ctx.strokeStyle = isBar ? '#0a0a0a' : isBeat ? '#e2e2e2' : '#f1f1f0';
      ctx.lineWidth = isBar ? 1 : 1;
      ctx.beginPath();
      ctx.moveTo(Math.round(x) + 0.5, 0);
      ctx.lineTo(Math.round(x) + 0.5, height);
      ctx.stroke();
    }
    ctx.strokeStyle = '#0a0a0a';
    ctx.beginPath();
    ctx.moveTo(KEY_W - 0.5, 0);
    ctx.lineTo(KEY_W - 0.5, height);
    ctx.stroke();
  }

  _drawKeyStrip() {
    const ctx = this.ctx;
    for (let row = 0; row < this.rows; row += 1) {
      const y = row * ROW_H;
      if (this.isDrum) {
        ctx.fillStyle = row % 2 === 0 ? '#ffffff' : '#f5f5f4';
        ctx.fillRect(0, y, KEY_W - 1, ROW_H);
        ctx.strokeStyle = '#e2e2e2';
        ctx.strokeRect(0.5, y + 0.5, KEY_W - 2, ROW_H - 1);
        ctx.fillStyle = '#6f6f6f';
        ctx.font = '9px ui-monospace, monospace';
        ctx.textBaseline = 'middle';
        ctx.fillText(DRUM_LABELS[DRUM_ORDER[row]] || DRUM_ORDER[row], 4, y + ROW_H / 2);
        continue;
      }
      const midi = 108 - row;
      const black = isBlackKey(midi);
      ctx.fillStyle = black ? '#0a0a0a' : '#ffffff';
      ctx.fillRect(0, y, KEY_W - 1, ROW_H);
      ctx.strokeStyle = '#e2e2e2';
      ctx.strokeRect(0.5, y + 0.5, KEY_W - 2, ROW_H - 1);
      if (!black && midi % 12 === 0) {
        ctx.fillStyle = '#6f6f6f';
        ctx.font = '9px ui-monospace, monospace';
        ctx.textBaseline = 'middle';
        ctx.fillText(`C${Math.floor(midi / 12) - 1}`, 20, y + ROW_H / 2);
      }
    }
  }

  _noteRect(note) {
    const row = pitchToRow(note.pitch, this.isDrum);
    if (row === null) return null;
    const x = this.beatToX(note.start);
    const width = Math.max(3, note.duration * this.pxPerBeat - 1);
    return { x, y: row * ROW_H + 1, w: width, h: ROW_H - 2, row };
  }

  _drawNotes() {
    if (!this.track) return;
    const ctx = this.ctx;
    this.track.notes.forEach((note, index) => {
      const rect = this._noteRect(note);
      if (!rect) return;
      const selected = this.selection.has(index);
      const alpha = 0.55 + 0.45 * (note.velocity / 127);
      ctx.globalAlpha = selected ? 1 : alpha;
      ctx.fillStyle = '#0a0a0a';
      ctx.fillRect(rect.x, rect.y, rect.w, rect.h);
      ctx.globalAlpha = 1;
      if (selected) {
        ctx.strokeStyle = '#ffffff';
        ctx.lineWidth = 1;
        ctx.strokeRect(rect.x + 0.5, rect.y + 0.5, rect.w - 1, rect.h - 1);
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(rect.x + rect.w - 3, rect.y + 2, 2, rect.h - 4);
      }
      if (rect.w > 30) {
        ctx.fillStyle = '#ffffff';
        ctx.font = '9px ui-monospace, monospace';
        ctx.textBaseline = 'middle';
        const label = this.isDrum
          ? (DRUM_LABELS[note.pitch] || note.pitch)
          : note.pitch;
        ctx.fillText(label, rect.x + 4, rect.y + rect.h / 2);
      }
    });
  }

  _drawMarquee() {
    if (!this.marquee) return;
    const ctx = this.ctx;
    const { x1, y1, x2, y2 } = this.marquee;
    ctx.save();
    ctx.strokeStyle = '#0a0a0a';
    ctx.setLineDash([4, 3]);
    ctx.strokeRect(Math.min(x1, x2), Math.min(y1, y2), Math.abs(x2 - x1), Math.abs(y2 - y1));
    ctx.fillStyle = 'rgba(10,10,10,0.05)';
    ctx.fillRect(Math.min(x1, x2), Math.min(y1, y2), Math.abs(x2 - x1), Math.abs(y2 - y1));
    ctx.restore();
  }

  _drawPlayhead() {
    const ctx = this.ctx;
    const x = this.beatToX(this.playhead);
    const height = this.rows * ROW_H;
    ctx.strokeStyle = '#b3261e';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, height);
    ctx.stroke();
  }

  renderRuler() {
    if (!this.score) return;
    const ctx = this.rulerCtx;
    const width = Math.max(320, this.scrollEl.clientWidth);
    const scrollLeft = this.scrollEl.scrollLeft;
    ctx.clearRect(0, 0, width, RULER_H);
    ctx.fillStyle = '#f5f5f4';
    ctx.fillRect(0, 0, width, RULER_H);

    const bpb = beatsPerBar(this.score.settings);
    const beats = Math.ceil(totalBeats(this.score)) + 4;
    ctx.font = '9px ui-monospace, monospace';
    ctx.textBaseline = 'bottom';
    for (let beat = 0; beat <= beats; beat += 1) {
      const x = this.beatToX(beat) - scrollLeft;
      if (x < 0 || x > width) continue;
      const isBar = Math.abs(beat % bpb) < 1e-6;
      ctx.strokeStyle = isBar ? '#0a0a0a' : '#c9c9c8';
      ctx.beginPath();
      ctx.moveTo(Math.round(x) + 0.5, isBar ? 8 : 16);
      ctx.lineTo(Math.round(x) + 0.5, RULER_H);
      ctx.stroke();
      if (isBar) {
        ctx.fillStyle = '#6f6f6f';
        ctx.fillText(String(Math.round(beat / bpb) + 1), x + 3, RULER_H - 3);
      }
    }
    const playX = this.beatToX(this.playhead) - scrollLeft;
    if (playX >= 0 && playX <= width) {
      ctx.fillStyle = '#b3261e';
      ctx.fillRect(playX - 1, 0, 2, RULER_H);
    }
    ctx.strokeStyle = '#0a0a0a';
    ctx.beginPath();
    ctx.moveTo(0, RULER_H - 0.5);
    ctx.lineTo(width, RULER_H - 0.5);
    ctx.stroke();
  }

  renderVelocity() {
    if (!this.track) return;
    const ctx = this.velocityCtx;
    const width = Math.max(320, this.scrollEl.clientWidth);
    const height = this.velocity.clientHeight || 88;
    const scrollLeft = this.scrollEl.scrollLeft;
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = '#f5f5f4';
    ctx.fillRect(0, 0, width, height);

    this.track.notes.forEach((note, index) => {
      const x = this.beatToX(note.start) - scrollLeft;
      if (x < -4 || x > width) return;
      const barHeight = Math.max(3, (note.velocity / 127) * (height - 16));
      ctx.fillStyle = this.selection.has(index) ? '#0a0a0a' : '#9a9a9a';
      ctx.fillRect(x, height - 12 - barHeight, Math.max(3, this.pxPerBeat * note.duration - 1), barHeight);
    });

    ctx.fillStyle = '#9a9a9a';
    ctx.font = '9px ui-monospace, monospace';
    ctx.fillText('VEL', 4, 12);
    ctx.strokeStyle = '#0a0a0a';
    ctx.beginPath();
    ctx.moveTo(0, height - 0.5);
    ctx.lineTo(width, height - 0.5);
    ctx.stroke();
  }

  _hitTest(x, y) {
    if (!this.track) return null;
    for (let index = this.track.notes.length - 1; index >= 0; index -= 1) {
      const note = this.track.notes[index];
      const rect = this._noteRect(note);
      if (!rect) continue;
      if (x >= rect.x && x <= rect.x + rect.w && y >= rect.y && y <= rect.y + rect.h) {
        return { index, note, rect, edge: x > rect.x + rect.w - 6 };
      }
    }
    return null;
  }

  _bind() {
    this.canvas.addEventListener('pointerdown', (event) => this._onPointerDown(event));
    this.canvas.addEventListener('pointermove', (event) => this._onPointerMove(event));
    this.canvas.addEventListener('pointerup', (event) => this._onPointerUp(event));
    this.canvas.addEventListener('pointercancel', (event) => this._onPointerUp(event));
    this.canvas.addEventListener('dblclick', (event) => this._onDoubleClick(event));
    this.canvas.addEventListener('contextmenu', (event) => {
      event.preventDefault();
      const hit = this._hitTest(event.offsetX, event.offsetY);
      if (hit) {
        this.track.notes.splice(hit.index, 1);
        this.selection = new Set();
        this.render();
        this.onChange('delete');
      }
    });
    this.canvas.addEventListener('wheel', (event) => {
      if (!(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      const next = Math.max(0.5, Math.min(4, this.zoom * (event.deltaY < 0 ? 1.2 : 0.83)));
      this.setZoom(Number(next.toFixed(2)));
    }, { passive: false });
  }

  _onPointerDown(event) {
    if (event.button !== 0) return;
    this.canvas.setPointerCapture(event.pointerId);
    const x = event.offsetX;
    const y = event.offsetY;
    const hit = this._hitTest(x, y);

    if (hit) {
      if (event.shiftKey) {
        if (this.selection.has(hit.index)) this.selection.delete(hit.index);
        else this.selection.add(hit.index);
      } else if (!this.selection.has(hit.index)) {
        this.selection = new Set([hit.index]);
      }
      this.onSelect(this.selection);

      const mode = event.altKey ? 'velocity' : hit.edge ? 'resize' : 'move';
      this.drag = {
        mode,
        startX: x,
        startY: y,
        changed: false,
        items: Array.from(this.selection).map((index) => {
          const note = this.track.notes[index];
          return {
            index,
            start: note.start,
            duration: note.duration,
            velocity: note.velocity,
            row: pitchToRow(note.pitch, this.isDrum),
          };
        }),
      };
      this.render();
      return;
    }

    if (!event.shiftKey) {
      this.selection = new Set();
      this.onSelect(this.selection);
    }
    this.marquee = { x1: x, y1: y, x2: x, y2: y, base: new Set(this.selection) };
    this.render();
  }

  _onPointerMove(event) {
    if (!this.drag && !this.marquee) return;
    const x = event.offsetX;
    const y = event.offsetY;

    if (this.marquee) {
      this.marquee.x2 = x;
      this.marquee.y2 = y;
      const left = Math.min(this.marquee.x1, x);
      const right = Math.max(this.marquee.x1, x);
      const top = Math.min(this.marquee.y1, y);
      const bottom = Math.max(this.marquee.y1, y);
      const selection = new Set(this.marquee.base);
      this.track.notes.forEach((note, index) => {
        const rect = this._noteRect(note);
        if (!rect) return;
        if (rect.x + rect.w >= left && rect.x <= right && rect.y + rect.h >= top && rect.y <= bottom) {
          selection.add(index);
        }
      });
      this.selection = selection;
      this.render();
      return;
    }

    const drag = this.drag;
    const deltaBeatsRaw = (x - drag.startX) / this.pxPerBeat;
    const deltaBeats = Math.round(deltaBeatsRaw / this.snap) * this.snap;
    const deltaRow = Math.round((y - drag.startY) / ROW_H);

    drag.items.forEach((item) => {
      const note = this.track.notes[item.index];
      if (!note) return;
      if (drag.mode === 'move') {
        note.start = Math.max(0, roundTo(item.start + deltaBeats, this.snap));
        const targetRow = Math.max(0, Math.min(this.rows - 1, item.row + deltaRow));
        note.pitch = rowToPitch(targetRow, this.isDrum);
      } else if (drag.mode === 'resize') {
        note.duration = Math.max(this.snap, roundTo(item.duration + deltaBeats, this.snap));
      } else if (drag.mode === 'velocity') {
        note.velocity = Math.max(1, Math.min(127, Math.round(item.velocity - (y - drag.startY) * 1.6)));
      }
    });
    drag.changed = true;
    this.render();
  }

  _onPointerUp() {
    if (this.marquee) {
      this.marquee = null;
      this.onSelect(this.selection);
      this.render();
      return;
    }
    if (this.drag) {
      const changed = this.drag.changed;
      this.drag = null;
      if (changed) this.onChange('edit');
      this.render();
    }
  }

  _onDoubleClick(event) {
    const x = event.offsetX;
    const y = event.offsetY;
    if (x < KEY_W) {
      const row = this.rowAt(y);
      const pitch = rowToPitch(row, this.isDrum);
      this.onPreview(pitch);
      return;
    }
    const beat = roundTo(this.xToBeat(x), this.snap);
    const row = this.rowAt(y);
    const pitch = rowToPitch(row, this.isDrum);
    const duration = Math.max(this.snap, this.snap * 2);
    this.track.notes.push({ pitch, start: beat, duration, velocity: 96 });
    this.selection = new Set([this.track.notes.length - 1]);
    this.onSelect(this.selection);
    this.onPreview(pitch);
    this.render();
    this.onChange('add');
  }
}

function roundTo(value, step) {
  return Math.round(value / step) * step;
}
