import test from 'node:test';
import assert from 'node:assert/strict';
import { wireAssistant } from '../app/assistant-panel.js';

class Element {
  constructor() { this.children = []; this.handlers = {}; this.value = ''; this.textContent = ''; this.disabled = false; }
  append(...children) { this.children.push(...children); }
  addEventListener(name, fn) { this.handlers[name] = fn; }
}
function setup(client) {
  const ids = Object.fromEntries(['assistant-mode', 'assistant-form', 'assistant-input', 'assistant-send', 'assistant-messages', 'assistant-feedback'].map(id => [id, new Element()]));
  const doc = { getElementById: id => ids[id], createElement: () => new Element() };
  const values = new Map();
  const storage = { getItem: key => values.get(key), setItem: (key, value) => values.set(key, value) };
  wireAssistant({ getSession: async () => null, translate: value => value, storage, documentRef: doc, createClient: () => client });
  return { ids, values };
}

test('Ask and Auto selection is saved and sent with chat', async () => {
  let request;
  const { ids, values } = setup({ chat: async body => { request = body; } });
  assert.equal(ids['assistant-mode'].value, 'ask_always');
  ids['assistant-mode'].value = 'auto'; ids['assistant-mode'].handlers.change();
  ids['assistant-input'].value = 'create task';
  await ids['assistant-form'].handlers.submit({ preventDefault() {} });
  assert.equal(values.get('fix-myself:assistant-mode'), 'auto');
  assert.equal(request.autonomyMode, 'auto');
  assert.equal(ids['assistant-send'].disabled, false);
});

test('failed approval stays actionable and is not marked approved', async () => {
  const client = {
    chat: async (_body, emit) => emit({ type: 'pending_action', data: { id: 'p', title: 'Change', preview: { items: [] } } }),
    approve: async (_id, _body, emit) => { emit({ type: 'error', data: { message: 'backend failed' } }); },
    reject: async () => {}
  };
  const { ids } = setup(client);
  ids['assistant-input'].value = 'create task';
  await ids['assistant-form'].handlers.submit({ preventDefault() {} });
  const card = ids['assistant-messages'].children[1];
  const approve = card.children[2], status = card.children[4];
  await approve.handlers.click();
  assert.equal(status.textContent, 'assistant.waiting');
  assert.equal(approve.disabled, false);
  assert.equal(ids['assistant-feedback'].textContent, 'backend failed');
});
