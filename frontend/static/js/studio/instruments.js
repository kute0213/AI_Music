/** 乐器加载、下拉填充与试听。 */
import { api } from '../api/client.js';

let instruments = [];
let previewAudio = null;

export async function loadInstruments() {
  if (instruments.length) return instruments;
  const data = await api.get('/instruments?enabled_only=1');
  instruments = data.items;
  return instruments;
}

export function getInstruments() {
  return instruments;
}

export function getInstrument(id) {
  return instruments.find((item) => item.id === id);
}

export function fillSelect(select, selectedId) {
  select.replaceChildren();
  const groups = new Map();
  instruments.forEach((item) => {
    if (!groups.has(item.family_name)) groups.set(item.family_name, []);
    groups.get(item.family_name).push(item);
  });
  groups.forEach((items, family) => {
    const group = document.createElement('optgroup');
    group.label = family;
    items.forEach((item) => {
      const option = document.createElement('option');
      option.value = item.id;
      option.textContent = item.name;
      if (item.id === selectedId) option.selected = true;
      group.append(option);
    });
    select.append(group);
  });
}

export function preview(instrumentId, note = 'C4') {
  const target = instruments.find((item) => item.id === instrumentId);
  const pitch = target && target.family === 'drum' ? 'kick' : note;
  if (previewAudio) previewAudio.pause();
  previewAudio = new Audio(
    `/api/v1/instruments/${instrumentId}/preview.wav?note=${encodeURIComponent(pitch)}&duration=1.6`
  );
  previewAudio.play().catch(() => {});
}

export function isDrum(instrumentId) {
  return instrumentId === 'drum_kit_standard';
}
