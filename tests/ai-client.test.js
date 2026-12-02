import test from 'node:test';
import assert from 'node:assert/strict';
import { createAIClient, normalizeAIServiceURL, readAIEvents } from '../app/ai-client.js';

function stream(chunks) {
  const encoder = new TextEncoder();
  return new Response(new ReadableStream({
    start(controller) { for (const chunk of chunks) controller.enqueue(encoder.encode(chunk)); controller.close(); }
  }), { headers: { 'content-type': 'text/event-stream; charset=utf-8' } });
}

test('SSE handles split CRLF, Unicode, multiple events and incomplete frames', async () => {
  const events = [];
  await readAIEvents(stream([': keepalive\r', '\nevent: text\r\ndata: {"delta":"xin ', 'chào"}\r\n\r', '\nevent: done\ndata: {"turnId":"1"}\n\n', 'event: text\ndata: {"delta":"partial"}']), event => events.push(event));
  assert.deepEqual(events, [
    { type: 'text', data: { delta: 'xin chào' } },
    { type: 'done', data: { turnId: '1' } }
  ]);
});

test('rejects unsafe service URLs and non-stream responses', async () => {
  assert.throws(() => normalizeAIServiceURL('http://example.com'));
  assert.throws(() => normalizeAIServiceURL('https://user:pass@example.com'));
  assert.equal(normalizeAIServiceURL('http://127.0.0.1:8000/'), 'http://127.0.0.1:8000');
  await assert.rejects(readAIEvents(new Response('ok'), () => {}), /invalid event stream/);
});

test('chat and approval use current token and encode action identifiers', async () => {
  const requests = [];
  const client = createAIClient({ baseURL: 'http://127.0.0.1:8000', getAccessToken: async () => 'token', fetchImpl: async (url, options) => {
    requests.push({ url, options }); return stream(['event: done\ndata: {}\n\n']);
  } });
  await client.chat({ message: 'hello' }, () => {});
  await client.approve('a/b', { editedArgs: { title: 'x' } }, () => {});
  assert.equal(requests[0].options.headers.Authorization, 'Bearer token');
  assert.equal(requests[0].options.redirect, 'error');
  assert.equal(JSON.parse(requests[0].options.body).message, 'hello');
  assert.match(requests[1].url, /a%2Fb\/approve$/);
});

test('does not make a request without a session', async () => {
  let called = false;
  const client = createAIClient({ baseURL: 'https://example.com', getAccessToken: async () => null, fetchImpl: async () => { called = true; } });
  await assert.rejects(client.chat({ message: 'hello' }, () => {}), /Sign in/);
  assert.equal(called, false);
});

test('SSE decodes UTF-8 characters split between network chunks', async () => {
  const bytes = new TextEncoder().encode('event: text\ndata: {"delta":"sữa"}\n\nevent: done\ndata: {}\n\n');
  const chunks = Array.from(bytes, byte => Uint8Array.of(byte));
  const body = new ReadableStream({ start(controller) { for (const chunk of chunks) controller.enqueue(chunk); controller.close(); } });
  const response = new Response(body, { headers: { 'content-type': 'text/event-stream' } });
  const events = [];
  await readAIEvents(response, event => events.push(event));
  assert.equal(events[0].data.delta, 'sữa');
});

test('rejects HTTP errors and does not send credentials to redirects', async () => {
  const client = createAIClient({ baseURL: 'https://example.com', getAccessToken: async () => 'token', fetchImpl: async (_url, options) => {
    assert.equal(options.redirect, 'error');
    return new Response(null, { status: 401 });
  } });
  await assert.rejects(client.chat({ message: 'hello' }, () => {}), /HTTP 401/);
});


test('reports a stream that closes before done', async () => {
  await assert.rejects(
    readAIEvents(stream(['event: text\ndata: {"delta":"partial"}\n\n']), () => {}),
    /before completion/
  );
});
