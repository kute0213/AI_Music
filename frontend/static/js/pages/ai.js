/** AI 创作页：必须先有项目；左聊天（流式、JSON 折叠）右配置。 */
import { API_BASE } from '../config.js';
import { api } from '../api/client.js';
import { clear, el } from '../core/dom.js';
import { toast } from '../core/toast.js';

const state = {
  messages: [],
  streaming: false,
  controller: null,
  projectId: '',
  projectTitle: '',
  projects: [],
};

const chatLog = document.getElementById('chatLog');
const chatInput = document.getElementById('chatInput');
const sendBtn = document.getElementById('sendBtn');
const stopBtn = document.getElementById('stopBtn');
const chatBadge = document.getElementById('chatBadge');
const resultStatus = document.getElementById('resultStatus');
const projectSelect = document.getElementById('projectSelect');
const newProjectForm = document.getElementById('newProjectForm');

function scrollLog() {
  chatLog.scrollTop = chatLog.scrollHeight;
}

function emptyLog(text = '描述你想要的音乐，AI 会写入当前项目') {
  clear(chatLog);
  chatLog.append(
    el('div', { class: 'empty' }, [
      el('div', { class: 'empty__icon', text: '♪' }),
      el('p', { text }),
      el('p', { class: 'tiny muted', text: 'AI 会先说明改动，再把完整乐谱折叠保存' }),
    ])
  );
}

function splitText(text) {
  const index = text.indexOf('```');
  if (index < 0) return { prose: text.trim(), json: '' };
  const tail = text.slice(index).replace(/^```(?:json)?/i, '').replace(/```\s*$/, '');
  return { prose: text.slice(0, index).trim(), json: tail.trim() };
}

function renderAssistant(bubble, fullText, streaming) {
  const body = bubble.querySelector('.ai-msg__body');
  const { prose, json } = splitText(fullText || '');
  body.textContent = prose || (json ? (streaming ? '正在生成乐谱…' : '已生成乐谱。') : '');
  body.classList.toggle('is-streaming', Boolean(streaming));
  let details = bubble.querySelector('.ai-json');
  if (json) {
    if (!details) {
      details = el('details', { class: 'ai-msg__raw ai-json' }, [
        el('summary', { text: '' }),
        el('pre', { text: '' }),
      ]);
      bubble.append(details);
    }
    details.querySelector('summary').textContent =
      `乐谱 JSON（${json.length} 字符${streaming ? '，生成中' : ''}）`;
    details.querySelector('pre').textContent = json;
  }
  scrollLog();
}

function addMessage(role, text = '') {
  if (chatLog.querySelector('.empty')) clear(chatLog);
  const bubble = el('article', { class: `ai-msg ai-msg--${role}` }, [
    el('div', { class: 'ai-msg__role', text: role === 'user' ? '你' : 'AI' }),
    el('div', { class: 'ai-msg__body', text: role === 'user' ? text : '' }),
  ]);
  chatLog.append(bubble);
  if (role === 'assistant') renderAssistant(bubble, text, false);
  scrollLog();
  return bubble;
}

function setReady() {
  const ready = Boolean(state.projectId);
  chatInput.disabled = state.streaming || !ready;
  sendBtn.disabled = state.streaming || !ready;
  chatInput.placeholder = ready ? '说出你的需求，Enter 发送，Shift+Enter 换行' : '先创建或选择项目后才能开始对话';
  if (state.streaming) {
    chatBadge.textContent = '生成中…';
    chatBadge.className = 'badge badge--info';
  } else if (ready) {
    chatBadge.textContent = state.projectTitle || '已选择项目';
    chatBadge.className = 'badge badge--success';
  } else {
    chatBadge.textContent = '未选择项目';
    chatBadge.className = 'badge badge--muted';
  }
}

function setBusy(busy) {
  state.streaming = busy;
  stopBtn.hidden = !busy;
  setReady();
}

async function loadProjects(selectId = '') {
  const data = await api.get('/projects?page=1&size=100');
  state.projects = data.items;
  const options = [el('option', { value: '', text: state.projects.length ? '请选择项目' : '还没有项目，请先新建' })];
  state.projects.forEach((item) => {
    options.push(el('option', { value: String(item.id), text: `${item.title} · ${item.tempo} BPM` }));
  });
  projectSelect.replaceChildren(...options);
  const target = selectId || state.projectId || (state.projects[0] ? String(state.projects[0].id) : '');
  if (target && state.projects.some((item) => String(item.id) === String(target))) {
    await selectProject(String(target));
  } else {
    state.projectId = '';
    state.projectTitle = '';
    setReady();
    emptyLog(state.projects.length ? '选择项目后开始对话' : '先在右侧新建一个项目');
    if (!state.projects.length) showNewProject(true);
  }
}

async function selectProject(projectId) {
  state.projectId = String(projectId);
  const item = state.projects.find((row) => String(row.id) === String(projectId));
  state.projectTitle = item ? item.title : '';
  projectSelect.value = state.projectId;
  state.messages = [];
  setReady();
  await loadHistory();
}

async function loadHistory() {
  if (!state.projectId) return;
  try {
    const data = await api.get(`/ai/chat/history?project_id=${state.projectId}`);
    clear(chatLog);
    if (!data.items.length) {
      emptyLog('这个项目还没有对话，描述你想怎么写');
      return;
    }
    data.items.forEach((item) => addMessage(item.role, item.content));
  } catch (error) {
    toast('对话记录加载失败');
  }
}

function showNewProject(show) {
  newProjectForm.hidden = !show;
  if (show) document.getElementById('newProjectName').focus();
}

async function createProject(name) {
  const payload = await api.post('/projects', { title: name });
  const project = payload.project || payload;
  toast('项目已创建');
  showNewProject(false);
  document.getElementById('newProjectName').value = '';
  await loadProjects(String(project.id));
}

function fillStyles(styles) {
  const select = document.getElementById('style');
  select.replaceChildren(
    el('option', { value: '', text: '由 AI 决定' }),
    ...styles.map((style) => el('option', { value: style, text: style }))
  );
}

function fillInstruments(instruments) {
  const host = document.getElementById('instrumentChoices');
  clear(host);
  instruments.forEach((item) => {
    const input = el('input', { type: 'checkbox', value: item.id });
    host.append(
      el('label', { class: 'instrument-option' }, [
        el('span', { text: item.name }),
        el('span', { class: 'tiny muted', text: item.family }),
        input,
      ])
    );
  });
}

function selectedInstruments() {
  return [...document.querySelectorAll('#instrumentChoices input:checked')].map((input) => input.value);
}

function showResult(data) {
  const tracks = (data.score?.tracks || []).length;
  const notes = (data.score?.tracks || []).reduce((sum, track) => sum + (track.notes || []).length, 0);
  const tempo = data.score?.settings?.tempo;
  clear(resultStatus);
  resultStatus.append(
    el('p', { text: `已写入项目：${state.projectTitle} · ${tracks} 轨 · ${notes} 音符 · ${tempo} BPM` })
  );
  if (data.warnings?.length) {
    resultStatus.append(el('p', { class: 'tiny muted', text: data.warnings.join('；') }));
  }
  resultStatus.append(
    el('a', { class: 'btn btn--block', href: `/studio?id=${state.projectId}`, text: '打开编曲台' })
  );
}

async function handleEvent(event, raw) {
  let data = {};
  try {
    data = JSON.parse(raw || '{}');
  } catch (error) {
    data = {};
  }
  const bubble = chatLog.querySelector('.ai-msg--assistant:last-of-type');
  if (event === 'delta') {
    if (!bubble) return;
    bubble.dataset.text = (bubble.dataset.text || '') + (data.text || '');
    renderAssistant(bubble, bubble.dataset.text, true);
    return;
  }
  if (event === 'done') {
    if (bubble) renderAssistant(bubble, bubble.dataset.text || '', false);
    showResult(data);
    setReady();
    return;
  }
  if (event === 'error') {
    const message = data.message || '生成失败';
    if (bubble) {
      bubble.classList.add('ai-msg--error');
      const body = bubble.querySelector('.ai-msg__body');
      body.textContent = message;
      body.classList.remove('is-streaming');
      if (data.raw) {
        body.append(
          el('details', { class: 'ai-msg__raw' }, [
            el('summary', { text: '查看模型原始输出' }),
            el('pre', { text: data.raw }),
          ])
        );
      }
    }
    toast(message);
  }
}

async function send() {
  const text = chatInput.value.trim();
  if (!text || state.streaming || !state.projectId) return;
  chatInput.value = '';
  state.messages.push({ role: 'user', content: text });
  addMessage('user', text);
  const bubble = addMessage('assistant', '');
  bubble.dataset.text = '';
  setBusy(true);
  clear(resultStatus);

  const payload = {
    project_id: Number(state.projectId),
    messages: state.messages.slice(-20),
    settings: {
      style: document.getElementById('style').value || undefined,
      instruments: selectedInstruments(),
    },
  };

  const controller = new AbortController();
  state.controller = controller;
  try {
    const response = await fetch(`${API_BASE}/ai/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });
    if (!response.ok || !response.body) {
      let message = `请求失败（${response.status}）`;
      try {
        const data = await response.json();
        message = data.message || message;
      } catch (error) {
        /* 忽略非 JSON 错误体 */
      }
      await handleEvent('error', JSON.stringify({ message }));
      return;
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let assistantText = '';
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let index = buffer.indexOf('\n\n');
      while (index >= 0) {
        const chunk = buffer.slice(0, index);
        buffer = buffer.slice(index + 2);
        index = buffer.indexOf('\n\n');
        let eventName = 'message';
        const dataLines = [];
        for (const line of chunk.split('\n')) {
          if (line.startsWith('event:')) eventName = line.slice(6).trim();
          else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
        }
        const raw = dataLines.join('\n');
        if (eventName === 'delta') {
          try {
            assistantText += JSON.parse(raw || '{}').text || '';
          } catch (error) {
            /* 忽略无法解析的片段 */
          }
        }
        await handleEvent(eventName, raw);
      }
    }
    if (assistantText) {
      state.messages.push({ role: 'assistant', content: assistantText });
    }
  } catch (error) {
    if (error.name !== 'AbortError') {
      await handleEvent('error', JSON.stringify({ message: error.message || '网络异常' }));
    }
  } finally {
    setBusy(false);
    chatInput.focus();
  }
}

async function init() {
  emptyLog();
  setReady();
  document.getElementById('chatForm').addEventListener('submit', (event) => {
    event.preventDefault();
    void send();
  });
  chatInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      void send();
    }
  });
  stopBtn.addEventListener('click', () => {
    state.controller?.abort();
    toast('已停止生成');
  });
  projectSelect.addEventListener('change', (event) => {
    if (event.target.value) void selectProject(event.target.value);
    else {
      state.projectId = '';
      state.projectTitle = '';
      setReady();
    }
  });
  document.getElementById('newProjectBtn').addEventListener('click', () => showNewProject(newProjectForm.hidden));
  document.getElementById('cancelNewProject').addEventListener('click', () => showNewProject(false));
  newProjectForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const name = document.getElementById('newProjectName').value.trim();
    if (!name) {
      toast('请填写项目名称');
      return;
    }
    try {
      await createProject(name);
    } catch (error) {
      toast(error.message || '创建失败');
    }
  });

  try {
    const status = await api.get('/ai/status');
    document.getElementById('aiStatus').textContent = status.available
      ? `已接入 ${status.provider} · ${status.model}`
      : '未配置 AI 服务：对话会直接报错，请先到设置填写';
    fillStyles(status.styles);
    fillInstruments(status.instruments);
  } catch (error) {
    document.getElementById('aiStatus').textContent = 'AI 状态获取失败';
  }
  try {
    await loadProjects(new URLSearchParams(window.location.search).get('project') || '');
  } catch (error) {
    toast('项目列表加载失败');
  }
}

window.__pageCleanup = () => {
  state.controller?.abort();
};

void init();
