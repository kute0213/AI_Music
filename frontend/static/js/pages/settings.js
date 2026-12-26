/** 设置：本地偏好。 */
import { api } from '../api/client.js';
import { formatBytes } from '../core/format.js';
import { toast, toastError } from '../core/toast.js';
import { confirmDialog } from '../core/ui.js';

const FIELDS = [
  'max_render_seconds', 'max_upload_mb',
  'ai_provider', 'ai_model', 'ai_base_url', 'ai_timeout_sec',
];

function fill(settings) {
  FIELDS.forEach((key) => {
    const node = document.getElementById(key);
    if (node && settings[key] !== undefined) node.value = settings[key];
  });
  document.getElementById('ai_auto_fallback').checked = String(settings.ai_auto_fallback) !== '0';
  document.getElementById('use_soundfont').checked = String(settings.use_soundfont) !== '0';
  const keyNode = document.getElementById('ai_api_key');
  if (settings.ai_api_key_set) {
    keyNode.placeholder = `已配置（${settings.ai_api_key}）`;
    keyNode.value = '';
    document.getElementById('keyHint').textContent = '留空表示不修改；清空按钮会移除密钥';
  } else {
    keyNode.placeholder = 'sk-…';
    document.getElementById('keyHint').textContent = '未配置密钥时使用本地规则生成';
  }
}

async function loadSettings() {
  const data = await api.get('/settings');
  fill(data.settings);
}

async function loadInfo() {
  const data = await api.get('/settings/info');
  const storage = data.storage;
  const ffmpeg = data.ffmpeg || {};
  const rows = [
    ['版本', `v${data.version}`],
    ['渲染文件', formatBytes(storage.renders_bytes)],
    ['录音文件', formatBytes(storage.recordings_bytes)],
    ['数据库', formatBytes(storage.db_bytes)],
    ['FFmpeg', ffmpeg.available ? `已安装 ${ffmpeg.version}` : '未安装'],
  ];
  const list = document.getElementById('storageInfo');
  list.replaceChildren();
  rows.forEach(([label, value]) => {
    const dt = document.createElement('dt');
    dt.textContent = label;
    const dd = document.createElement('dd');
    dd.textContent = value;
    list.append(dt, dd);
  });
  document.getElementById('ffmpegHint').textContent = ffmpeg.available
    ? ''
    : '未检测到 FFmpeg：MP3/OGG 导出不可用，可先导出 WAV。Windows 可执行 winget install Gyan.FFmpeg，安装后重启本程序；也可设置环境变量 FFMPEG_BIN 指向 ffmpeg.exe。';
}

function collect() {
  const payload = {};
  FIELDS.forEach((key) => {
    const node = document.getElementById(key);
    if (node) payload[key] = node.value;
  });
  payload.ai_auto_fallback = document.getElementById('ai_auto_fallback').checked ? '1' : '0';
  payload.use_soundfont = document.getElementById('use_soundfont').checked ? '1' : '0';
  const key = document.getElementById('ai_api_key').value.trim();
  if (key && !key.startsWith('****')) payload.ai_api_key = key;
  return payload;
}

async function save(event) {
  event.preventDefault();
  const button = document.getElementById('saveSettingsBtn');
  const state = document.getElementById('saveState');
  button.disabled = true;
  state.textContent = '保存中…';
  try {
    const data = await api.put('/settings', collect());
    fill(data.settings);
    state.textContent = `已保存 ${new Date().toLocaleTimeString('zh-CN', { hour12: false })}`;
    toast(`已保存 ${data.updated.length} 项设置`, 'success');
  } catch (error) {
    state.textContent = '保存失败';
    toastError(error);
  } finally {
    button.disabled = false;
  }
}

async function clearKey() {
  try {
    await api.put('/settings', { ai_api_key: '' });
    document.getElementById('ai_api_key').value = '';
    toast('已清空 API Key', 'success');
    await loadSettings();
  } catch (error) {
    toastError(error);
  }
}

async function testAi() {
  const node = document.getElementById('aiTestResult');
  node.textContent = '测试中…';
  const payload = {
    ai_provider: document.getElementById('ai_provider').value,
    ai_base_url: document.getElementById('ai_base_url').value,
    ai_model: document.getElementById('ai_model').value,
    ai_timeout_sec: document.getElementById('ai_timeout_sec').value,
  };
  const key = document.getElementById('ai_api_key').value.trim();
  if (key && !key.startsWith('****')) payload.ai_api_key = key;
  try {
    const data = await api.post('/settings/test-ai', payload, { timeout: 60000 });
    node.textContent = `连通正常，耗时 ${data.latency_ms} ms；${data.message}`;
    toast('AI 连通正常', 'success');
  } catch (error) {
    node.textContent = error.message;
    toastError(error);
  }
}

async function cleanup() {
  const ok = await confirmDialog('清理所有试听缓存？已导出的文件不受影响。', { confirmText: '清理' });
  if (!ok) return;
  try {
    const data = await api.post('/settings/maintenance/cleanup', { scope: 'previews' });
    toast(`已清理 ${data.removed} 个文件`, 'success');
    await loadInfo();
  } catch (error) {
    toastError(error);
  }
}

async function loadSoundfont() {
  if (!document.getElementById('sfState')) return;
  const data = await api.get('/settings/soundfont');
  const state = document.getElementById('sfState');
  const meta = document.getElementById('sfMeta');
  const progress = document.getElementById('sfProgress');
  if (data.installed) {
    state.textContent = `已安装：${data.file}（${data.size_mb} MB）`;
    meta.textContent = data.presets
      ? `${data.presets} 个预设 · ${data.samples} 个采样`
      : '音源已就绪，渲染时自动载入';
  } else {
    state.textContent = '未安装音源，当前使用内置合成音色';
    meta.textContent = '下载或上传 .sf2 后，全部乐器改用采样播放';
  }
  const job = data.download || {};
  if (job.state === 'downloading' || job.state === 'extracting') {
    progress.textContent = `${job.message || '处理中'} ${job.progress || 0}%`;
    setTimeout(() => loadSoundfont().catch(() => {}), 1500);
  } else if (job.state === 'failed') {
    progress.textContent = `失败：${job.message}`;
  } else if (job.state === 'done') {
    progress.textContent = job.message || '安装完成';
  } else {
    progress.textContent = '';
  }
  document.getElementById('sfDeleteBtn').disabled = !data.installed;
}

async function downloadSoundfont() {
  const button = document.getElementById('sfDownloadBtn');
  button.disabled = true;
  try {
    await api.post('/settings/soundfont/download', {});
    toast('已开始下载音源，完成后自动生效', 'success');
    await loadSoundfont();
  } catch (error) {
    toastError(error);
  } finally {
    button.disabled = false;
  }
}

async function uploadSoundfont(file) {
  const form = new FormData();
  form.append('file', file);
  const progress = document.getElementById('sfProgress');
  progress.textContent = '上传中…';
  try {
    await api.upload('/settings/soundfont/upload', form);
    toast('音源已上传', 'success');
    await loadSoundfont();
  } catch (error) {
    progress.textContent = '';
    toastError(error);
  }
}

async function deleteSoundfont() {
  const ok = await confirmDialog('删除已安装的音源？删除后回退到内置合成音色。', { confirmText: '删除' });
  if (!ok) return;
  try {
    await api.del('/settings/soundfont');
    toast('已删除音源', 'success');
    await loadSoundfont();
  } catch (error) {
    toastError(error);
  }
}

async function main() {
  document.getElementById('settingsForm').addEventListener('submit', save);
  document.getElementById('clearKeyBtn').addEventListener('click', clearKey);
  document.getElementById('testAiBtn').addEventListener('click', testAi);
  document.getElementById('cleanupBtn').addEventListener('click', cleanup);
  document.getElementById('sfDownloadBtn').addEventListener('click', downloadSoundfont);
  document.getElementById('sfDeleteBtn').addEventListener('click', deleteSoundfont);
  document.getElementById('sfUploadInput').addEventListener('change', (event) => {
    const file = event.target.files && event.target.files[0];
    if (file) uploadSoundfont(file);
    event.target.value = '';
  });
  document.getElementById('ai_provider').addEventListener('change', (event) => {
    const provider = event.target.value;
    const baseUrl = document.getElementById('ai_base_url');
    if (provider === 'deepseek' && !baseUrl.value) baseUrl.value = 'https://api.deepseek.com/v1';
    if (provider === 'openai' && !baseUrl.value) baseUrl.value = 'https://api.openai.com/v1';
    if (provider === 'none') baseUrl.value = '';
  });
  try {
    await Promise.all([loadSettings(), loadInfo(), loadSoundfont()]);
  } catch (error) {
    toastError(error);
  }
}

main();
