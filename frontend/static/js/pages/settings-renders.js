/** 渲染任务。 */
import { api } from '../api/client.js';
import { clear, el } from '../core/dom.js';
import { formatDate } from '../core/format.js';
import { toast, toastError } from '../core/toast.js';
import { confirmDialog } from '../core/ui.js';

let page = 1;
let totalPages = 1;
let timer = null;

const STATUS_LABELS = {
  pending: '排队',
  running: '渲染中',
  done: '完成',
  failed: '失败',
  canceled: '已取消',
};

async function load() {
  const tbody = document.getElementById('renderRows');
  const status = document.getElementById('statusFilter').value;
  try {
    const data = await api.get(`/settings/renders?page=${page}&size=15${status ? `&status=${status}` : ''}`);
    totalPages = Math.max(1, data.pages);
    clear(tbody);
    if (!data.items.length) {
      tbody.append(el('tr', {}, [el('td', { colspan: '7', class: 'muted small', text: '暂无任务' })]));
    }
    let hasActive = false;
    data.items.forEach((item) => {
      if (item.status === 'pending' || item.status === 'running') hasActive = true;
      tbody.append(rowFor(item));
    });
    document.getElementById('renderMeta').textContent = `共 ${data.total} 个任务`;
    renderPager(data.page, totalPages);
    schedule(hasActive);
  } catch (error) {
    toastError(error);
  }
}

function schedule(active) {
  if (timer) clearTimeout(timer);
  timer = setTimeout(load, active ? 2500 : 10000);
}

function rowFor(item) {
  const actions = el('div', { class: 'table__actions' });
  if (item.status === 'failed') {
    const retry = el('button', { class: 'btn btn--sm', type: 'button', text: '重试' });
    retry.addEventListener('click', async () => {
      try {
        await api.post(`/settings/renders/${item.id}/retry`, {});
        toast('已重新排队', 'success');
        load();
      } catch (error) {
        toastError(error);
      }
    });
    actions.append(retry);
  }
  const remove = el('button', { class: 'btn btn--sm btn--danger', type: 'button', text: '删除' });
  remove.addEventListener('click', async () => {
    const ok = await confirmDialog('删除该渲染任务与文件？', { confirmText: '删除', danger: true });
    if (!ok) return;
    try {
      await api.del(`/settings/renders/${item.id}`);
      toast('已删除', 'success');
      load();
    } catch (error) {
      toastError(error);
    }
  });
  actions.append(remove);

  return el('tr', {}, [
    el('td', { class: 'mono tiny', text: item.id.slice(0, 10) }),
    el('td', { class: 'small truncate', text: item.project_title || '-' }),
    el('td', { class: 'small', text: `${item.kind}/${item.format}` }),
    el('td', {}, [
      el('span', {
        class: `badge ${item.status === 'failed' ? 'badge--danger' : item.status === 'done' ? '' : 'badge--muted'}`,
        text: STATUS_LABELS[item.status] || item.status,
      }),
    ]),
    el('td', { class: 'small mono', text: `${item.progress}%` }),
    el('td', { class: 'small muted', text: formatDate(item.created_at) }),
    el('td', {}, [actions]),
  ]);
}

function renderPager(current, pages) {
  const host = document.getElementById('renderPager');
  clear(host);
  const prev = el('button', { class: 'pager__btn', type: 'button', text: '‹' });
  prev.disabled = current <= 1;
  prev.addEventListener('click', () => {
    page = Math.max(1, page - 1);
    load();
  });
  const next = el('button', { class: 'pager__btn', type: 'button', text: '›' });
  next.disabled = current >= pages;
  next.addEventListener('click', () => {
    page = Math.min(pages, page + 1);
    load();
  });
  host.append(prev, el('span', { class: 'small muted', text: `${current} / ${pages}` }), next);
}

function main() {
  document.getElementById('statusFilter').addEventListener('change', () => {
    page = 1;
    load();
  });
  document.getElementById('refreshBtn').addEventListener('click', load);
  load();
}

window.__pageCleanup = () => clearTimeout(timer);

main();
