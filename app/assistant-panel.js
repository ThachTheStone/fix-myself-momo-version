import { createAIClient } from './ai-client.js';

// Browser preview connects to the local service. The BE remains the authority for task data.
export function wireAssistant({ getSession, translate, storage = localStorage, documentRef = document, createClient = createAIClient }) {
  const el = id => documentRef.getElementById(id);
  const mode = el('assistant-mode');
  const form = el('assistant-form');
  const input = el('assistant-input');
  const send = el('assistant-send');
  const messages = el('assistant-messages');
  const feedback = el('assistant-feedback');
  const key = 'fix-myself:assistant-mode';
  mode.value = storage.getItem(key) === 'auto' ? 'auto' : 'ask_always';
  mode.addEventListener('change', () => storage.setItem(key, mode.value));
  const conversationId = crypto.randomUUID();
  const client = createClient({
    baseURL: 'http://127.0.0.1:8000',
    getAccessToken: async () => (await getSession())?.access_token
  });
  const text = (tag, value) => { const node = documentRef.createElement(tag); node.textContent = value; return node; };
  let busy = false;
  const onEvent = event => {
    if (event.type === 'text') messages.append(text('p', String(event.data.delta || '')));
    else if (event.type === 'error') feedback.textContent = String(event.data.message || translate('assistant.failed'));
    else if (event.type === 'tool_done') messages.append(text('p', `✓ ${event.data.summary || event.data.tool}`));
    else if (event.type === 'client_action') messages.append(text('p', translate('assistant.clientActionUnsupported')));
    else if (event.type === 'pending_action') {
      const card = documentRef.createElement('section');
      card.className = 'panel notice';
      card.append(text('strong', String(event.data.title || translate('assistant.waiting'))));
      card.append(text('pre', JSON.stringify(event.data.preview, null, 2)));
      const approve = text('button', translate('assistant.approve'));
      const reject = text('button', translate('assistant.reject'));
      approve.type = reject.type = 'button';
      approve.className = 'button primary'; reject.className = 'button secondary';
      const status = text('p', translate('assistant.waiting'));
      let timer;
      const expire = () => { approve.disabled = reject.disabled = true; status.textContent = translate('assistant.expired'); };
      const until = Date.parse(event.data.expiresAt);
      if (Number.isFinite(until)) timer = setTimeout(expire, Math.max(0, Math.min(until - Date.now(), 2147483647)));
      const act = async accepted => {
        approve.disabled = reject.disabled = true;
        feedback.textContent = '';
        try {
          if (accepted) {
            let actionError = null;
            let completed = false;
            await client.approve(event.data.id, {}, result => {
              if (result.type === 'error') actionError = result.data.message || translate('assistant.failed');
              if (result.type === 'tool_done' || result.type === 'client_action') completed = true;
              onEvent(result);
            });
            if (actionError || !completed) throw new Error(actionError || translate('assistant.failed'));
          } else await client.reject(event.data.id);
          clearTimeout(timer);
          status.textContent = translate(accepted ? 'assistant.approved' : 'assistant.rejected');
        } catch (error) {
          if (/HTTP 410/.test(error.message)) expire();
          else { approve.disabled = reject.disabled = false; feedback.textContent = error.message; }
        }
      };
      approve.addEventListener('click', () => act(true));
      reject.addEventListener('click', () => act(false));
      card.append(approve, reject, status); messages.append(card);
    }
  };
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const message = input.value.trim();
    if (!message || busy) return;
    busy = true; send.disabled = true; feedback.textContent = '';
    messages.append(text('p', message)); input.value = '';
    let pending = false;
    try {
      await client.chat({ message, conversationId, autonomyMode: mode.value }, event => {
        if (event.type === 'pending_action') pending = true;
        // Do not let the model claim a pending action has already been applied.
        if (pending && event.type === 'text') return;
        onEvent(event);
      });
      if (pending) messages.append(text('p', translate('assistant.pendingText')));
    } catch (error) { feedback.textContent = error.message || translate('assistant.failed'); }
    finally { busy = false; send.disabled = false; }
  });
}
