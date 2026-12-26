/** 工作台：快速入口 + 最近项目 + 乐器速览。 */
import { api } from '../api/client.js';
import { clear, el } from '../core/dom.js';
import { toastError } from '../core/toast.js';

let previewAudio = null;

async function loadRecent() {
  const host = document.getElementById('recentProjects');
  if (!host) return;
  try {
    const data = await api.get('/projects?size=4');
    clear(host);
    if (!data.items.length) {
      host.append(
        el('a', { class: 'card card--link', href: '/studio' }, [
          el('div', { class: 'card__body' }, [
            el('div', { class: 'badge' }, ['空']),
            el('h3', { text: '创建第一个项目', style: 'margin-top:12px' }),
            el('p', { class: 'muted small', text: '从空白钢琴轨或示例模板开始' }),
          ]),
        ])
      );
      return;
    }
    data.items.forEach((item) => {
      host.append(
        el('a', { class: 'card card--link', href: `/studio?id=${item.id}` }, [
          el('div', { class: 'card__body' }, [
            el('div', { class: 'row row--between' }, [
              el('span', { class: 'badge badge--muted', text: `${item.bars} 小节` }),
              el('span', { class: 'tiny muted mono', text: `${item.tempo} BPM` }),
            ]),
            el('h3', { text: item.title, style: 'margin-top:12px' }),
            el('p', { class: 'muted small', text: `${item.track_count} 轨 · ${item.duration_sec.toFixed(1)} 秒` }),
          ]),
        ])
      );
    });
  } catch (error) {
    host.replaceChildren(el('p', { class: 'muted small', text: '项目加载失败，请确认服务已启动' }));
  }
}

async function loadInstruments() {
  const host = document.getElementById('instrumentGrid');
  if (!host) return;
  try {
    const data = await api.get('/instruments?enabled_only=1');
    clear(host);
    data.items.slice(0, 8).forEach((item) => {
      const button = el('button', { class: 'btn btn--sm', type: 'button', text: '试听' });
      button.addEventListener('click', () => preview(item, button));
      host.append(
        el('div', { class: 'card' }, [
          el('div', { class: 'card__body' }, [
            el('div', { class: 'row row--between' }, [
              el('strong', { text: item.name }),
              el('span', { class: 'badge badge--muted', text: item.family_name }),
            ]),
            el('p', { class: 'muted small', text: item.description, style: 'margin:8px 0 12px' }),
            el('div', { class: 'row row--between' }, [
              el('span', { class: 'tiny mono muted', text: `${item.range.low} – ${item.range.high}` }),
              button,
            ]),
          ]),
        ])
      );
    });
  } catch (error) {
    host.replaceChildren(el('p', { class: 'muted small', text: '乐器加载失败' }));
  }
}

function preview(item, button) {
  if (previewAudio) {
    previewAudio.pause();
    previewAudio = null;
  }
  const note = item.id === 'drum_kit_standard' ? 'kick' : 'C4';
  const url = `/api/v1/instruments/${item.id}/preview.wav?note=${encodeURIComponent(note)}&duration=2`;
  previewAudio = new Audio(url);
  button.textContent = '播放中';
  previewAudio.addEventListener('ended', () => {
    button.textContent = '试听';
  });
  previewAudio.addEventListener('error', () => {
    button.textContent = '试听';
    toastError(new Error('试听失败'));
  });
  previewAudio.play().catch(() => {
    button.textContent = '试听';
    toastError(new Error('浏览器阻止了播放'));
  });
}

async function main() {
  await Promise.all([loadRecent(), loadInstruments()]);
}

main();
