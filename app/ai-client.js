// Client for the AI service's authenticated HTTP and SSE contract.
export function normalizeAIServiceURL(value) {
  const url = new URL(String(value).trim());
  const local = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname);
  if (url.username || url.password || url.search || url.hash || (url.protocol !== 'https:' && !(url.protocol === 'http:' && local))) {
    throw new Error('AI service requires HTTPS or a local HTTP address.');
  }
  return url.href.replace(/\/$/, '');
}

export async function readAIEvents(response, onEvent) {
  if (!response.ok) throw new Error(`AI service returned HTTP ${response.status}.`);
  if (!response.body || !response.headers.get('content-type')?.toLowerCase().startsWith('text/event-stream')) {
    throw new Error('AI service returned an invalid event stream.');
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let event = 'message';
  let data = [];
  let sawDone = false;
  const line = (value) => {
    if (!value) {
      if (data.length) {
        if (event === 'done') sawDone = true;
        onEvent({ type: event, data: JSON.parse(data.join('\n')) });
      }
      event = 'message'; data = [];
    } else if (!value.startsWith(':')) {
      const colon = value.indexOf(':');
      const field = colon < 0 ? value : value.slice(0, colon);
      let content = colon < 0 ? '' : value.slice(colon + 1);
      if (content.startsWith(' ')) content = content.slice(1);
      if (field === 'event') event = content;
      if (field === 'data') data.push(content);
    }
  };
  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      let match;
      while ((match = /\r\n|\r|\n/.exec(buffer))) {
        // A CR at the end of a chunk may be the first half of CRLF.
        if (!done && match[0] === '\r' && match.index === buffer.length - 1) break;
        line(buffer.slice(0, match.index));
        buffer = buffer.slice(match.index + match[0].length);
      }
      if (done) break;
    }
    // An incomplete event is not dispatched: the stream may have been interrupted.
    if (!sawDone) throw new Error('AI event stream ended before completion.');
  } finally {
    reader.releaseLock();
  }
}

export function createAIClient({ baseURL, getAccessToken, fetchImpl = fetch }) {
  const base = normalizeAIServiceURL(baseURL);
  async function request(path, { body, json = true, signal, stream = true } = {}, onEvent = () => {}) {
    const token = await getAccessToken();
    if (!token) throw new Error('Sign in before using the assistant.');
    const headers = { Authorization: `Bearer ${token}` };
    if (json && body !== undefined) headers['Content-Type'] = 'application/json';
    const response = await fetchImpl(`${base}${path}`, {
      method: 'POST', headers, body: json && body !== undefined ? JSON.stringify(body) : body,
      signal, redirect: 'error'
    });
    if (stream) return readAIEvents(response, onEvent);
    if (!response.ok) throw new Error(`AI service returned HTTP ${response.status}.`);
  }
  const actionPath = (id, action) => `/ai/actions/${encodeURIComponent(id)}/${action}`;
  return {
    chat: (body, onEvent, signal) => request('/ai/chat', { body, signal }, onEvent),
    approve: (id, body, onEvent, signal) => request(actionPath(id, 'approve'), { body, signal }, onEvent),
    reject: (id, signal) => request(actionPath(id, 'reject'), { stream: false, signal }),
    document: (file, onEvent, signal) => {
      const body = new FormData(); body.append('file', file);
      return request('/ai/documents', { body, json: false, signal }, onEvent);
    },
    proactive: (trigger, onEvent, signal) => {
      if (!['morning_plan', 'overdue', 'due_soon'].includes(trigger)) throw new Error('Invalid trigger.');
      return request(`/ai/proactive/run?trigger=${trigger}`, { signal }, onEvent);
    }
  };
}
