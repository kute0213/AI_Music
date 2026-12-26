/** 录音页：MediaRecorder 录制 + 录音库。 */
import { api, downloadFile } from '../api/client.js';
import { clear, el } from '../core/dom.js';
import { formatBytes, formatClock, formatDate } from '../core/format.js';
import { toast, toastError } from '../core/toast.js';
import { confirmDialog } from '../core/ui.js';

let mediaRecorder = null;
let chunks = [];
let stream = null;
let startedAt = 0;
let timerHandle = null;
let analyser = null;
let levelHandle = null;
let currentAudio = null;
let disposed = false;

const mimeCandidates = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/mp4',
  'audio/ogg;codecs=opus',
];

function pickMime() {
  if (!window.MediaRecorder) return '';
  return mimeCandidates.find((type) => MediaRecorder.isTypeSupported(type)) || '';
}

function updateTimer() {
  const seconds = (Date.now() - startedAt) / 1000;
  document.getElementById('recordTimer').textContent = formatClock(seconds);
}

function startLevelMeter() {
  const analyserNode = analyser;
  const buffer = new Uint8Array(analyserNode.frequencyBinCount);
  const tick = () => {
    analyserNode.getByteTimeDomainData(buffer);
    let peak = 0;
    for (let index = 0; index < buffer.length; index += 1) {
      peak = Math.max(peak, Math.abs(buffer[index] - 128) / 128);
    }
    document.getElementById('recordLevel').style.width = `${Math.min(100, peak * 140)}%`;
    levelHandle = requestAnimationFrame(tick);
  };
  tick();
}

async function startRecording() {
  if (!navigator.mediaDevices || !window.MediaRecorder) {
    toast('当前浏览器不支持录音', 'error');
    return;
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false },
    });
  } catch (error) {
    toast('无法访问麦克风，请检查浏览器权限', 'error');
    return;
  }
  const audioContext = new (window.AudioContext || window.webkitAudioContext)();
  const source = audioContext.createMediaStreamSource(stream);
  analyser = audioContext.createAnalyser();
  analyser.fftSize = 1024;
  source.connect(analyser);

  const mimeType = pickMime();
  mediaRecorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
  chunks = [];
  mediaRecorder.addEventListener('dataavailable', (event) => {
    if (event.data && event.data.size) chunks.push(event.data);
  });
  mediaRecorder.addEventListener('stop', () => {
    if (!disposed) uploadRecording(mimeType || 'audio/webm');
  });
  mediaRecorder.start(200);

  startedAt = Date.now();
  timerHandle = setInterval(updateTimer, 100);
  startLevelMeter();

  document.getElementById('recordBtn').disabled = true;
  document.getElementById('stopBtn').disabled = false;
  document.getElementById('recordHint').textContent = '录制中…';
}

function stopRecording() {
  if (!mediaRecorder) return;
  mediaRecorder.stop();
  mediaRecorder = null;
  clearInterval(timerHandle);
  cancelAnimationFrame(levelHandle);
  document.getElementById('recordLevel').style.width = '0%';
  document.getElementById('recordBtn').disabled = false;
  document.getElementById('stopBtn').disabled = true;
  document.getElementById('recordHint').textContent = '正在上传…';
  if (stream) {
    stream.getTracks().forEach((track) => track.stop());
    stream = null;
  }
}

async function uploadRecording(mimeType) {
  if (!chunks.length) {
    document.getElementById('recordHint').textContent = '没有录到音频';
    return;
  }
  const blob = new Blob(chunks, { type: mimeType.split(';')[0] });
  chunks = [];
  const extension = mimeType.includes('mp4') ? 'm4a' : mimeType.includes('ogg') ? 'ogg' : 'webm';
  const duration = (Date.now() - startedAt) / 1000;
  const form = new FormData();
  form.append('file', blob, `recording.${extension}`);
  form.append('title', `录音 ${new Date().toLocaleString('zh-CN')}`);
  form.append('duration_sec', String(duration));
  try {
    await api.upload('/recordings', form);
    toast('上传成功', 'success');
    document.getElementById('recordHint').textContent = '已保存到录音库';
    loadRecordings();
  } catch (error) {
    toastError(error);
    document.getElementById('recordHint').textContent = '上传失败';
  }
}

async function fetchBlobUrl(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error('无法读取音频');
  const blob = await response.blob();
  return URL.createObjectURL(blob);
}

async function playRecording(item) {
  if (currentAudio) currentAudio.pause();
  try {
    const url = await fetchBlobUrl(`/api/v1/recordings/${item.id}/stream`);
    currentAudio = new Audio(url);
    await currentAudio.play();
  } catch (error) {
    toastError(error);
  }
}

function rowFor(item) {
  const play = el('button', { class: 'btn btn--sm', type: 'button', text: '播放' });
  play.addEventListener('click', () => playRecording(item));
  const download = el('button', { class: 'btn btn--sm', type: 'button', text: '下载' });
  download.addEventListener('click', () => {
    downloadFile(`/recordings/${item.id}/stream?download=1`, `${item.title}.webm`).catch(toastError);
  });
  const rename = el('button', { class: 'btn btn--sm', type: 'button', text: '改名' });
  rename.addEventListener('click', async () => {
    const title = window.prompt('新的标题', item.title);
    if (!title) return;
    try {
      await api.patch(`/recordings/${item.id}`, { title });
      toast('已更新', 'success');
      loadRecordings();
    } catch (error) {
      toastError(error);
    }
  });
  const remove = el('button', { class: 'btn btn--sm btn--danger', type: 'button', text: '删除' });
  remove.addEventListener('click', async () => {
    const ok = await confirmDialog(`删除录音「${item.title}」？`, { confirmText: '删除', danger: true });
    if (!ok) return;
    try {
      await api.del(`/recordings/${item.id}`);
      toast('已删除', 'success');
      loadRecordings();
    } catch (error) {
      toastError(error);
    }
  });

  return el('tr', {}, [
    el('td', {}, [el('strong', { text: item.title })]),
    el('td', { class: 'mono-num', text: formatClock(item.duration_sec) }),
    el('td', { class: 'mono-num small', text: formatBytes(item.size_bytes) }),
    el('td', { class: 'small muted', text: formatDate(item.created_at) }),
    el('td', {}, [el('div', { class: 'table__actions' }, [play, download, rename, remove])]),
  ]);
}

async function loadRecordings() {
  const tbody = document.getElementById('recordingRows');
  try {
    const data = await api.get('/recordings?size=20');
    clear(tbody);
    if (!data.items.length) {
      tbody.append(
        el('tr', {}, [
          el('td', { colspan: '5' }, [
            el('div', { class: 'empty' }, [el('p', { text: '还没有录音，点击上方按钮开始' })]),
          ]),
        ])
      );
    }
    data.items.forEach((item) => tbody.append(rowFor(item)));
    document.getElementById('recordingMeta').textContent = `共 ${data.total} 条`;
    document.getElementById('recPageInfo').textContent = `第 ${data.page} / ${Math.max(1, data.pages)} 页`;
  } catch (error) {
    toastError(error);
  }
}

async function main() {
  document.getElementById('recordBtn').addEventListener('click', startRecording);
  document.getElementById('stopBtn').addEventListener('click', stopRecording);
  await loadRecordings();
}

window.__pageCleanup = () => {
  disposed = true;
  clearInterval(timerHandle);
  if (levelHandle) cancelAnimationFrame(levelHandle);
  if (stream) stream.getTracks().forEach((track) => track.stop());
  if (currentAudio) currentAudio.pause();
};

main();
