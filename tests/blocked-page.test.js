import assert from 'node:assert/strict';
import test from 'node:test';

test('the blocked page does not offer access when rule status is invalid', async (t) => {
  const original = {
    chrome: globalThis.chrome,
    document: globalThis.document,
    location: globalThis.location,
    performance: globalThis.performance,
    setInterval: globalThis.setInterval
  };
  const elements = new Map();
  const element = (id) => {
    if (!elements.has(id)) elements.set(id, { hidden: true, textContent: '', addEventListener() {} });
    return elements.get(id);
  };
  globalThis.document = { getElementById: element };
  globalThis.location = new URL('chrome-extension://test/blocked.html#blocked.test');
  globalThis.performance = { getEntriesByType: () => [{ type: 'navigate' }] };
  globalThis.setInterval = () => 0;
  globalThis.chrome = {
    runtime: { sendMessage: async ({ type }) => ({ result: type === 'sync' ? {} : undefined }) },
    storage: { onChanged: { addListener() {} } }
  };
  t.after(() => {
    for (const [key, value] of Object.entries(original)) globalThis[key] = value;
  });

  await import('../extension/blocked.js');
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(element('continue').hidden, true);
  assert.notEqual(element('heading').textContent, 'Site available');
});
