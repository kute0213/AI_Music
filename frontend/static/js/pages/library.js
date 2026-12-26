/** 项目库：每个乐曲都是一个项目。 */
import { api, downloadFile } from '../api/client.js';
import { clear, el } from '../core/dom.js';
import { formatDate, formatDuration } from '../core/format.js';
import { toast, toastError } from '../core/toast.js';
import { bindModalClose, closeModal, confirmDialog, openModal } from '../core/ui.js';

let page = 1;
let query = '';
let totalPages = 1;
let templates = [];

async function loadProjects() {
  const host = document.getElementById('projectGrid');
  host.innerHTML = '<div class="skeleton" style="height:160px"></div><div class="skeleton" style="height:160px"></div>';
  try {
    const data = await api.get(`/projects?page=${page}&size=12&q=${encodeURIComponent(query)}`);
    totalPages = Math.max(1, data.pages);
    clear(host);
    if (!data.items.length) {
      host.append(
        el('div', { class: 'empty', style: 'grid-column:1/-1' }, [
          el('div', { class: 'empty__icon', text: '♬' }),
          el('p', { text: query ? '没有匹配的项目' : '还没有项目' }),
          el('button', { class: 'btn btn--sm btn--primary', type: 'button', text: '新建项目', onclick: openNewProject }),
        ])
      );
    }
    data.items.forEach((item) => host.append(projectCard(item)));
    document.getElementById('libraryMeta').textContent = `共 ${data.total} 个项目`;
    document.getElementById('pageInfo').textContent = `第 ${data.page} / ${totalPages} 页`;
    renderPager(data.page, totalPages);
  } catch (error) {
    toastError(error);
  }
}

function projectCard(item) {
  const actions = el('div', { class: 'card__actions' });
  actions.append(
    el('a', { class: 'btn btn--sm', href: `/studio?id=${item.id}`, text: '打开' }),
    iconButton('复制', async () => {
      try {
        const data = await api.post(`/projects/${item.id}/duplicate`, {});
        toast('已复制项目', 'success');
        window.location.assign(`/studio?id=${data.project.id}`);
      } catch (error) {
        toastError(error);
      }
    }),
    iconButton('MIDI', () => {
      downloadFile(`/projects/${item.id}/export?format=midi`, `${item.title}.mid`).catch(toastError);
    }),
    iconButton('删除', async () => {
      const ok = await confirmDialog(`删除项目《${item.title}》？该操作不可恢复。`, {
        confirmText: '删除',
        danger: true,
      });
      if (!ok) return;
      try {
        await api.del(`/projects/${item.id}`);
        toast('已删除项目', 'success');
        loadProjects();
      } catch (error) {
        toastError(error);
      }
    }, 'btn--danger')
  );

  return el('article', { class: 'card project-card' }, [
    el('div', { class: 'card__body' }, [
      el('div', { class: 'row row--between' }, [
        el('span', { class: 'badge badge--muted', text: item.description || '空白项目' }),
        el('span', { class: 'tiny mono muted', text: `v${item.version}` }),
      ]),
      el('h3', { class: 'project-card__title' }, [
        el('a', { href: `/studio?id=${item.id}`, text: item.title }),
      ]),
      el('dl', { class: 'project-meta' }, [
        meta('速度', `${item.tempo} BPM`),
        meta('长度', `${item.bars} 小节`),
        meta('轨道', `${item.track_count}`),
        meta('时长', formatDuration(item.duration_sec)),
      ]),
      el('p', { class: 'tiny muted', text: `更新于 ${formatDate(item.updated_at)}` }),
    ]),
    el('div', { class: 'card__foot' }, [actions]),
  ]);
}

function meta(label, value) {
  return el('div', {}, [el('dt', { text: label }), el('dd', { text: value })]);
}

function iconButton(text, handler, extra = '') {
  const button = el('button', { class: `btn btn--sm ${extra}`.trim(), type: 'button', text });
  button.addEventListener('click', handler);
  return button;
}

function renderPager(current, pages) {
  const host = document.getElementById('pager');
  clear(host);
  const prev = el('button', { class: 'pager__btn', type: 'button', text: '‹' });
  prev.disabled = current <= 1;
  prev.addEventListener('click', () => {
    page = Math.max(1, page - 1);
    loadProjects();
  });
  host.append(prev);
  const start = Math.max(1, current - 2);
  const end = Math.min(pages, start + 4);
  for (let index = start; index <= end; index += 1) {
    const button = el('button', { class: 'pager__btn', type: 'button', text: String(index) });
    if (index === current) button.setAttribute('aria-current', 'true');
    button.addEventListener('click', () => {
      page = index;
      loadProjects();
    });
    host.append(button);
  }
  const next = el('button', { class: 'pager__btn', type: 'button', text: '›' });
  next.disabled = current >= pages;
  next.addEventListener('click', () => {
    page = Math.min(pages, page + 1);
    loadProjects();
  });
  host.append(next);
}

async function loadTemplates() {
  const host = document.getElementById('templateGrid');
  try {
    const data = await api.get('/projects/templates');
    templates = data.items;
    clear(host);
    const select = document.getElementById('newTemplate');
    clear(select);
    select.append(el('option', { value: '', text: '空白项目' }));
    templates.forEach((item) => {
      select.append(el('option', { value: String(item.id), text: item.title }));
      host.append(
        el('article', { class: 'card' }, [
          el('div', { class: 'card__body' }, [
            el('div', { class: 'row row--between' }, [
              el('span', { class: 'badge badge--muted', text: `${item.bars} 小节` }),
              el('span', { class: 'tiny mono muted', text: `${item.tempo} BPM` }),
            ]),
            el('h3', { style: 'margin-top:12px', text: item.title }),
            el('p', { class: 'small muted', style: 'margin-top:4px', text: item.description || '示例模板' }),
          ]),
          el('div', { class: 'card__foot' }, [
            el('button', {
              class: 'btn btn--sm btn--primary',
              type: 'button',
              text: '基于模板新建',
              onclick: () => openNewProject(item),
            }),
          ]),
        ])
      );
    });
  } catch (error) {
    host.replaceChildren(el('p', { class: 'muted small', text: '模板加载失败' }));
  }
}

function openNewProject(template = null) {
  const form = document.getElementById('newProjectForm');
  form.reset();
  document.getElementById('newTitle').value = template ? `${template.title} 副本` : '未命名项目';
  document.getElementById('newTempo').value = template ? template.tempo : 96;
  document.getElementById('newBars').value = template ? template.bars : 16;
  document.getElementById('newTemplate').value = template ? String(template.id) : '';
  openModal('newProjectModal');
  document.getElementById('newTitle').select();
}

async function createProject(event) {
  event.preventDefault();
  const submit = event.submitter;
  if (submit) submit.disabled = true;
  try {
    const title = document.getElementById('newTitle').value.trim() || '未命名项目';
    const templateId = document.getElementById('newTemplate').value;
    const payload = { title };
    if (templateId) {
      payload.template_id = Number(templateId);
    } else {
      payload.tempo = Number(document.getElementById('newTempo').value) || 96;
      payload.bars = Number(document.getElementById('newBars').value) || 16;
    }
    const data = await api.post('/projects', payload);
    closeModal('newProjectModal');
    window.location.assign(`/studio?id=${data.project.id}`);
  } catch (error) {
    toastError(error);
  } finally {
    if (submit) submit.disabled = false;
  }
}

function bindEvents() {
  bindModalClose();
  document.getElementById('newProjectBtn').addEventListener('click', () => openNewProject());
  document.getElementById('newProjectForm').addEventListener('submit', createProject);
  document.getElementById('newTemplate').addEventListener('change', (event) => {
    const selected = templates.find((item) => String(item.id) === event.target.value);
    if (selected) {
      document.getElementById('newTempo').value = selected.tempo;
      document.getElementById('newBars').value = selected.bars;
    }
  });
  document.getElementById('searchBtn').addEventListener('click', () => {
    query = document.getElementById('searchInput').value.trim();
    page = 1;
    loadProjects();
  });
  document.getElementById('searchInput').addEventListener('keydown', (event) => {
    if (event.key === 'Enter') document.getElementById('searchBtn').click();
  });
  const fileInput = document.getElementById('importFile');
  document.getElementById('importBtn').addEventListener('click', () => fileInput.click());
  fileInput.addEventListener('change', async () => {
    if (!fileInput.files.length) return;
    const form = new FormData();
    form.append('file', fileInput.files[0]);
    try {
      const data = await api.upload('/projects/import', form);
      toast('导入成功', 'success');
      window.location.assign(`/studio?id=${data.project.id}`);
    } catch (error) {
      toastError(error);
    } finally {
      fileInput.value = '';
    }
  });
}

async function main() {
  bindEvents();
  await Promise.all([loadProjects(), loadTemplates()]);
}

main();
