const ACCESS_KEY = 'aitutor_access';
const REFRESH_KEY = 'aitutor_refresh';

export function saveTokens(access, refresh) {
  if (access) localStorage.setItem(ACCESS_KEY, access);
  if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
}

export function clearTokens() {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

export function hasToken() {
  return Boolean(localStorage.getItem(ACCESS_KEY));
}

export class ApiError extends Error {
  constructor(message, status = 0, code = 'NETWORK_ERROR', details = null) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function tryRefresh() {
  const refresh = localStorage.getItem(REFRESH_KEY);
  if (!refresh) return false;
  try {
    const res = await fetch('/api/auth/token/refresh/', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({refresh}),
    });
    if (!res.ok) return false;
    const data = await res.json();
    saveTokens(data.access);
    return true;
  } catch {
    return false;
  }
}

export async function authFetch(path, options = {}, retry = true) {
  const headers = new Headers(options.headers || {});
  const token = localStorage.getItem(ACCESS_KEY);
  if (token) headers.set('Authorization', `Bearer ${token}`);
  let res;
  try {
    res = await fetch(path, {...options, headers});
  } catch {
    throw new ApiError('Không thể kết nối đến máy chủ. Vui lòng thử lại.');
  }
  if (res.status === 401 && retry && token) {
    if (await tryRefresh()) return authFetch(path, options, false);
    clearTokens();
    window.dispatchEvent(new Event('aitutor:logout'));
  }
  return res;
}

async function toError(res) {
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  const err = (data && data.error) || {};
  let message = err.message || `Yêu cầu thất bại (HTTP ${res.status}).`;
  if (!err.message && res.status >= 502) message = 'Dịch vụ đang tạm thời không khả dụng. Vui lòng thử lại sau.';
  return new ApiError(message, res.status, err.code || `HTTP_${res.status}`, err);
}

export async function request(path, {method = 'GET', body} = {}) {
  const options = {method};
  if (body instanceof FormData) {
    options.body = body;
  } else if (body !== undefined) {
    options.body = JSON.stringify(body);
    options.headers = {'Content-Type': 'application/json'};
  }
  const res = await authFetch(path, options);
  if (!res.ok) throw await toError(res);
  if (res.status === 204) return null;
  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

export async function requestBlob(path) {
  const res = await authFetch(path);
  if (!res.ok) throw await toError(res);
  return res.blob();
}

export async function streamPost(path, body, onEvent) {
  const res = await authFetch(path, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body),
  });
  if (!res.ok) throw await toError(res);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const {done, value} = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, {stream: true});
    let index = buffer.indexOf('\n\n');
    while (index >= 0) {
      const block = buffer.slice(0, index);
      buffer = buffer.slice(index + 2);
      let event = 'message';
      let data = '';
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) event = line.slice(6).trim();
        else if (line.startsWith('data:')) data += line.slice(5).trim();
      }
      if (data) onEvent(event, JSON.parse(data));
      index = buffer.indexOf('\n\n');
    }
  }
}

export async function downloadFile(path, filename) {
  const blob = await requestBlob(path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function openFile(path) {
  const blob = await requestBlob(path);
  const url = URL.createObjectURL(blob);
  window.open(url, '_blank');
}
