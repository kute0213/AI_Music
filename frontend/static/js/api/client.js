/** 统一请求封装：超时、错误归一。自部署版本无需鉴权。 */
import { API_BASE } from '../config.js';

export class ApiError extends Error {
  constructor(code, message, details = {}, status = 0) {
    super(message || '请求失败');
    this.name = 'ApiError';
    this.code = code;
    this.details = details;
    this.status = status;
  }
}

async function parse(response) {
  let payload = null;
  try {
    payload = await response.json();
  } catch (error) {
    payload = null;
  }
  if (!payload) {
    throw new ApiError(50000, '服务返回异常', {}, response.status);
  }
  if (payload.code !== 0) {
    throw new ApiError(payload.code, payload.message, payload.details || {}, response.status);
  }
  return payload.data;
}

async function request(method, path, body, options = {}) {
  const url = path.startsWith('http') ? path : `${API_BASE}${path}`;
  const init = {
    method,
    headers: { Accept: 'application/json' },
    signal: AbortSignal.timeout(options.timeout || 30000),
  };
  if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(url, init);
  } catch (error) {
    throw new ApiError(0, '网络异常，请检查服务是否在运行', {}, 0);
  }
  return parse(response);
}

export const api = {
  get: (path, options) => request('GET', path, undefined, options),
  post: (path, body, options) => request('POST', path, body ?? {}, options),
  put: (path, body, options) => request('PUT', path, body ?? {}, options),
  patch: (path, body, options) => request('PATCH', path, body ?? {}, options),
  del: (path, options) => request('DELETE', path, undefined, options),
  async upload(path, formData) {
    const url = path.startsWith('http') ? path : `${API_BASE}${path}`;
    let response;
    try {
      response = await fetch(url, {
        method: 'POST',
        body: formData,
        signal: AbortSignal.timeout(120000),
      });
    } catch (error) {
      throw new ApiError(0, '上传失败，请检查服务是否在运行');
    }
    return parse(response);
  },
};

/** 下载文件（MIDI / 音频）。 */
export async function downloadFile(path, fallbackName = 'download') {
  const url = path.startsWith('http') ? path : `${API_BASE}${path}`;
  const response = await fetch(url);
  if (!response.ok) throw new ApiError(40001, '下载失败', {}, response.status);
  const blob = await response.blob();
  const disposition = response.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename\*=UTF-8''([^;]+)/i) || disposition.match(/filename="?([^";]+)"?/i);
  const name = match ? decodeURIComponent(match[1]) : fallbackName;
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 3000);
}

/** 轮询渲染任务直到完成/失败。 */
export async function pollRender(jobId, onProgress, timeoutMs = 180000) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    const job = await api.get(`/renders/${jobId}`);
    if (onProgress) onProgress(job);
    if (job.status === 'done') return job;
    if (job.status === 'failed') throw new ApiError(50002, job.error || '渲染失败');
    await new Promise((resolve) => setTimeout(resolve, 700));
  }
  throw new ApiError(50002, '渲染超时，请稍后重试');
}
