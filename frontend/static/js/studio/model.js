/** 乐谱模型与坐标计算（前端轻量版 score/v1）。 */
export const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
export const BLACK_KEYS = new Set([1, 3, 6, 8, 10]);
export const DRUM_ORDER = [
  'crash', 'ride', 'hihat_open', 'hihat_closed', 'tambourine', 'shaker', 'cowbell',
  'clap', 'rim', 'snare', 'tom_high', 'tom_mid', 'tom_low', 'kick',
];
export const DRUM_LABELS = {
  crash: '吊镲', ride: '叮叮镲', hihat_open: '开镲', hihat_closed: '闭镲',
  tambourine: '铃鼓', shaker: '沙锤', cowbell: '牛铃', clap: '拍手', rim: '鼓边',
  snare: '军鼓', tom_high: '高嗵', tom_mid: '中嗵', tom_low: '低嗵', kick: '底鼓',
};
export const DRUM_KIT = 'drum_kit_standard';

export function nameToMidi(name) {
  const match = /^([A-G])(#?)(-?\d+)$/.exec(String(name || '').trim());
  if (!match) return null;
  const semitone = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 }[match[1]];
  const accidental = match[2] === '#' ? 1 : 0;
  return (Number(match[3]) + 1) * 12 + semitone + accidental;
}

export function midiToName(midi) {
  const value = Math.max(0, Math.min(127, Math.round(midi)));
  return `${NOTE_NAMES[value % 12]}${Math.floor(value / 12) - 1}`;
}

export function isBlackKey(midi) {
  return BLACK_KEYS.has(((midi % 12) + 12) % 12);
}

export function isDrumTrack(track) {
  return track && track.instrument === DRUM_KIT;
}

export function beatsPerBar(settings) {
  const [numerator, denominator] = settings.time_signature || [4, 4];
  return (numerator * 4) / denominator;
}

export function totalBeats(score) {
  return score.settings.bars * beatsPerBar(score.settings);
}

export function lastBeat(score) {
  let end = 0;
  score.tracks.forEach((track) => {
    track.notes.forEach((note) => {
      end = Math.max(end, note.start + note.duration);
    });
  });
  return end;
}

export function durationSeconds(score) {
  const beats = Math.max(totalBeats(score), lastBeat(score));
  return (beats * 60) / Math.max(1, score.settings.tempo);
}

export function createEmptyScore(title = '未命名项目') {
  return {
    schema: 'score/v1',
    meta: { title, author: '', description: '', created_at: '' },
    settings: {
      tempo: 96,
      time_signature: [4, 4],
      key: 'C',
      mode: 'major',
      bars: 16,
      swing: 0,
      master_gain_db: 0,
      reverb: { enabled: true, mix: 0.18, decay: 2.4, predelay_ms: 20 },
      eq: { low_db: 0, mid_db: 0, high_db: 0 },
      metronome: false,
    },
    tracks: [
      {
        id: 'trk_1',
        name: '钢琴',
        instrument: 'keys_piano_grand',
        gain_db: -3,
        pan: 0,
        mute: false,
        solo: false,
        reverb_send: 0.2,
        octave_shift: 0,
        notes: [],
      },
    ],
  };
}

export function normalizeScore(raw) {
  const score = raw && typeof raw === 'object' ? raw : createEmptyScore();
  if (!score.settings) score.settings = createEmptyScore().settings;
  if (!Array.isArray(score.tracks) || !score.tracks.length) {
    score.tracks = createEmptyScore().tracks;
  }
  score.tracks.forEach((track, index) => {
    if (!track.id) track.id = `trk_${index + 1}`;
    if (!Array.isArray(track.notes)) track.notes = [];
    if (track.gain_db === undefined) track.gain_db = -3;
    if (track.pan === undefined) track.pan = 0;
    if (track.reverb_send === undefined) track.reverb_send = 0.2;
    if (track.octave_shift === undefined) track.octave_shift = 0;
  });
  return score;
}

export function findTrack(score, trackId) {
  return score.tracks.find((track) => track.id === trackId) || score.tracks[0];
}

export function cloneScore(score) {
  return JSON.parse(JSON.stringify(score));
}

export function noteId(trackId, index) {
  return `${trackId}:${index}`;
}

export function sortNotes(track) {
  track.notes.sort((a, b) => a.start - b.start || nameToMidi(a.pitch) - nameToMidi(b.pitch));
}

export function pitchToRow(pitch, drum) {
  if (drum) {
    const index = DRUM_ORDER.indexOf(String(pitch));
    return index >= 0 ? index : DRUM_ORDER.length - 1;
  }
  const midi = nameToMidi(pitch);
  return midi === null ? null : 108 - midi;
}

export function rowToPitch(row, drum) {
  if (drum) {
    return DRUM_ORDER[Math.max(0, Math.min(DRUM_ORDER.length - 1, Math.round(row)))];
  }
  return midiToName(108 - Math.round(row));
}
