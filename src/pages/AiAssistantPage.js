import { escapeHtml, showToast } from '../utils/dom.js';
import { renderSafetyBanner } from '../components/SafetyBanner.js';
import { renderProvenanceBadge } from '../components/ProvenanceBadge.js';
import { apiClient } from '../services/apiClient.js';
import { GrokVoiceClient } from '../services/grokVoiceClient.js';

let activeVoiceClient = null;

export function cleanupAiAssistantPage() {
  if (activeVoiceClient) {
    activeVoiceClient.stop();
    activeVoiceClient = null;
  }
}

export function renderAiAssistantPage(state) {
  const convs = state.conversations || [];
  const memories = state.assistantMemories || [];
  const activeConvId = state.activeConversationId || convs[0]?.id || '';

  return `
    ${renderSafetyBanner('default', 'SUB ROSA Grok-Ready Multilingual Assistant: Owns patient memory, Qdrant document RAG, and conversation history independently. Never diagnoses or prescribes.')}

    <div class="grid-split">
      <!-- Left/Main Stage: Grok Realtime Voice + Text Chat + Live Captions -->
      <div style="display:flex;flex-direction:column;gap:var(--space-5);">
        <section class="surface-card" aria-labelledby="grok-voice-title">
          <div class="card-header">
            <div>
              <h1 id="grok-voice-title" class="card-title" style="font-size:var(--text-xl);">Multilingual Voice &amp; RAG Assistant</h1>
              <p class="card-subtitle">
                Voice Engine: Grok Voice 3.0 (<code>grok-voice-latest</code>) • Status:
                <strong>${state.grokVoiceConfigured ? 'XAI_API_KEY Ready' : 'Key Not Set in .env (Safe Fallback Mode)'}</strong>
              </p>
            </div>
            <div style="display:flex;gap:var(--space-2);align-items:center;">
              <label for="assistant-lang" class="sr-only">Language</label>
              <select id="assistant-lang" class="field__select" style="width:auto;">
                <option value="en" ${state.preferredLanguage === 'en' ? 'selected' : ''}>English</option>
                <option value="hi" ${state.preferredLanguage === 'hi' ? 'selected' : ''}>Hindi (हिन्दी)</option>
                <option value="te" ${state.preferredLanguage === 'te' ? 'selected' : ''}>Telugu (తెలుగు)</option>
              </select>
            </div>
          </div>

          <div class="surface-card surface-card--subtle" style="display:flex;align-items:center;justify-content:space-between;gap:var(--space-4);flex-wrap:wrap;margin-block-end:var(--space-4);">
            <div style="display:flex;align-items:center;gap:var(--space-4);">
              <div class="voice-orb" id="voice-orb" aria-hidden="true">
                <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/>
                  <path d="M19 10v2a7 7 0 0 1-14 0v-2M12 19v4M8 23h8"/>
                </svg>
              </div>
              <div>
                <div style="font-size:var(--text-sm);font-weight:700;" id="voice-status-text">Voice Disconnected</div>
                <p class="card-subtitle" id="voice-live-caption" style="max-inline-size:440px;">Live captions appear here during voice speech (auto-detects EN / HI / TE).</p>
              </div>
            </div>
            <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;">
              <button type="button" class="btn btn--teal btn--sm" id="voice-start-btn">Start Voice</button>
              <button type="button" class="btn btn--sm" id="voice-interrupt-btn" disabled>Interrupt</button>
              <button type="button" class="btn btn--danger btn--sm" id="voice-stop-btn" disabled>End Call</button>
            </div>
          </div>

          <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;margin-block-end:var(--space-3);">
            <button type="button" class="btn btn--sm" data-quick-prompt="Explain my hemoglobin report">Cite Hemoglobin Report</button>
            <button type="button" class="btn btn--sm" data-quick-prompt="Summarize my prescriptions">Prescription Summary</button>
            <button type="button" class="btn btn--sm" id="assistant-clear-btn">Clear View</button>
          </div>

          <div id="assistant-thread" style="display:flex;flex-direction:column;gap:var(--space-3);max-block-size:340px;overflow-y:auto;padding:var(--space-3);background:var(--color-bg-subtle);border:1px solid var(--color-border);border-radius:var(--radius-md);margin-block-end:var(--space-3);">
            ${state.assistantMessages
              .map(
                (m) => `
              <div class="surface-card ${m.sender === 'user' ? 'surface-card--sky' : ''}" style="padding:var(--space-3);max-inline-size:86%;align-self:${m.sender === 'user' ? 'flex-end' : 'flex-start'};">
                <div style="display:flex;justify-content:space-between;gap:8px;font-size:var(--text-xs);font-weight:700;color:var(--color-text-muted);margin-block-end:2px;">
                  <span>${m.sender === 'user' ? 'You' : 'SUB ROSA Assistant'}</span>
                  ${m.provenance ? renderProvenanceBadge(m.provenance) : ''}
                </div>
                <p style="font-size:var(--text-sm);">${escapeHtml(m.text)}</p>
                ${
                  m.citations?.length
                    ? `<div style="margin-block-start:6px;display:flex;gap:4px;flex-wrap:wrap;">
                        ${m.citations.map((c) => `<span class="badge badge--extracted">Source: ${escapeHtml(c.file_name)} (#${c.chunk_index})</span>`).join('')}
                       </div>`
                    : ''
                }
              </div>`
              )
              .join('')}
          </div>

          <div id="assistant-loading" hidden class="card-subtitle" style="margin-block-end:var(--space-2);">Searching Qdrant patient documents &amp; responding...</div>

          <form id="assistant-form" style="display:flex;gap:var(--space-2);">
            <label for="assistant-input" class="sr-only">Ask a question</label>
            <input id="assistant-input" class="field__input" placeholder="Ask in English, Hindi, or Telugu about your reports..." required>
            <button type="submit" class="btn btn--primary" id="assistant-send-btn">Send</button>
          </form>
        </section>
      </div>

      <!-- Right Column: Separate Memory Manager, Qdrant RAG Search & Conversation History -->
      <div style="display:flex;flex-direction:column;gap:var(--space-5);">
        <section class="surface-card">
          <div class="card-header">
            <div>
              <h2 class="card-title">Conversation History (${convs.length})</h2>
              <p class="card-subtitle">Persistent threads stored separately from memories.</p>
            </div>
            <button type="button" class="btn btn--sm" id="conv-new-btn">+ New Chat</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;">
            ${convs
              .map(
                (c) => `
              <div style="display:flex;gap:6px;align-items:center;">
                <button type="button" class="btn btn--sm ${c.id === activeConvId ? 'btn--primary' : ''}" style="flex:1;justify-content:flex-start;" data-conv-select="${escapeHtml(c.id)}">
                  ${escapeHtml(c.title)}
                </button>
                <button type="button" class="btn btn--danger btn--sm" data-conv-del="${escapeHtml(c.id)}" aria-label="Delete conversation">×</button>
              </div>`
              )
              .join('') || '<p class="card-subtitle">No saved conversations yet.</p>'}
          </div>
        </section>

        <section class="surface-card">
          <div class="card-header">
            <div>
              <h2 class="card-title">Long-Term User Memory (${memories.length})</h2>
              <p class="card-subtitle">User-controlled preferences &amp; context injected at session start.</p>
            </div>
          </div>
          <form id="memory-add-form" style="display:flex;gap:6px;margin-block-end:var(--space-3);">
            <label for="memory-input" class="sr-only">Add memory</label>
            <input id="memory-input" class="field__input" placeholder="e.g., Prefer Telugu explanations..." required>
            <button type="submit" class="btn btn--teal btn--sm">Save</button>
          </form>
          <div style="display:flex;flex-direction:column;gap:6px;">
            ${memories
              .map(
                (m) => `
              <div class="surface-card surface-card--subtle" style="padding:var(--space-2) var(--space-3);display:flex;justify-content:space-between;align-items:center;gap:8px;">
                <div style="font-size:var(--text-xs);">
                  <span class="badge badge--demo">${escapeHtml(m.category)}</span>
                  <span style="margin-inline-start:4px;">${escapeHtml(m.memory)}</span>
                </div>
                <button type="button" class="btn btn--danger btn--sm" data-mem-del="${escapeHtml(m.id)}">Forget</button>
              </div>`
              )
              .join('') || '<p class="card-subtitle">No saved memories.</p>'}
          </div>
        </section>

        <section class="surface-card">
          <div class="card-header">
            <div>
              <h2 class="card-title">Qdrant Patient RAG Search</h2>
              <p class="card-subtitle">Patient-scoped vector search over uploaded PDFs/extractions.</p>
            </div>
          </div>
          <form id="rag-test-form" style="display:flex;gap:6px;margin-block-end:var(--space-3);">
            <label for="rag-query-input" class="sr-only">Search uploaded knowledge</label>
            <input id="rag-query-input" class="field__input" placeholder="Search uploaded documents..." required>
            <button type="submit" class="btn btn--sm">Search</button>
          </form>
          <div id="rag-results-box" style="display:flex;flex-direction:column;gap:6px;font-size:var(--text-xs);">
            <span class="card-subtitle">Upload a digital PDF in Medical Documents to index chunks into local Qdrant.</span>
          </div>
        </section>
      </div>
    </div>
  `;
}

export function bindAiAssistantPage(root, store) {
  root.querySelector('#assistant-lang')?.addEventListener('change', (e) => {
    store.setLanguage(e.target.value);
  });

  root.querySelector('#assistant-clear-btn')?.addEventListener('click', () => {
    store.clearAssistantMessages();
  });

  // Voice Controls
  const statusEl = root.querySelector('#voice-status-text');
  const captionEl = root.querySelector('#voice-live-caption');
  const orbEl = root.querySelector('#voice-orb');
  const startBtn = root.querySelector('#voice-start-btn');
  const intBtn = root.querySelector('#voice-interrupt-btn');
  const stopBtn = root.querySelector('#voice-stop-btn');

  activeVoiceClient = new GrokVoiceClient({
    onStatus: (s) => {
      if (statusEl) statusEl.textContent = s;
      const connected = s.includes('Connected');
      if (intBtn) intBtn.disabled = !connected;
      if (stopBtn) stopBtn.disabled = !connected;
      if (startBtn) startBtn.disabled = connected;
    },
    onCaption: (txt) => {
      if (captionEl) captionEl.textContent = txt;
    },
    onSpeaking: (isSpeaking) => {
      orbEl?.classList.toggle('is-speaking', isSpeaking);
    },
    onTranscriptTurn: (sender, text) => {
      store.addAssistantMessage({
        id: `v-${Date.now()}`,
        sender,
        lang: store.getState().preferredLanguage,
        text,
        provenance: sender === 'user' ? 'patient_provided' : 'ai_suggested'
      });
    },
    onError: (msg) => {
      if (statusEl) statusEl.textContent = 'Voice Not Connected';
      if (captionEl) captionEl.textContent = msg;
      showToast(msg);
    }
  });

  startBtn?.addEventListener('click', () => activeVoiceClient?.start());
  intBtn?.addEventListener('click', () => activeVoiceClient?.interrupt());
  stopBtn?.addEventListener('click', () => activeVoiceClient?.stop());

  // Text Chat
  const submitPrompt = async (text) => {
    const state = store.getState();
    const lang = state.preferredLanguage || 'en';
    const loadingEl = root.querySelector('#assistant-loading');
    const sendBtn = root.querySelector('#assistant-send-btn');

    store.addAssistantMessage({ id: `u-${Date.now()}`, sender: 'user', lang, text, provenance: 'patient_provided' });
    if (loadingEl) loadingEl.hidden = false;
    if (sendBtn) sendBtn.disabled = true;

    try {
      const res = await apiClient.queryAssistant(text, lang, state.activeConversationId || null);
      if (res.conversation_id && res.conversation_id !== state.activeConversationId) {
        store.state.activeConversationId = res.conversation_id;
      }
      store.addAssistantMessage({
        id: `a-${Date.now() + 1}`,
        sender: 'assistant',
        lang,
        text: res.reply,
        citations: res.citations || [],
        provenance: res.provenance || 'ai_suggested'
      });
      await store.refreshFromBackend();
    } catch (err) {
      showToast(`Assistant error: ${err.message}`);
    } finally {
      if (loadingEl) loadingEl.hidden = true;
      if (sendBtn) sendBtn.disabled = false;
    }
  };

  root.querySelectorAll('[data-quick-prompt]').forEach((btn) => {
    btn.addEventListener('click', () => submitPrompt(btn.getAttribute('data-quick-prompt')));
  });

  root.querySelector('#assistant-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const input = root.querySelector('#assistant-input');
    if (input?.value.trim()) submitPrompt(input.value.trim());
  });

  // Conversation History Actions
  root.querySelector('#conv-new-btn')?.addEventListener('click', async () => {
    const res = await apiClient.createConversation('New Health Discussion');
    store.setAssistantThread(res.conversation.id, []);
    await store.refreshFromBackend();
  });

  root.querySelectorAll('[data-conv-select]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const id = btn.getAttribute('data-conv-select');
      const thread = await apiClient.getConversation(id);
      store.setAssistantThread(
        id,
        (thread.messages || []).map((m) => ({
          id: m.id,
          sender: m.role === 'user' ? 'user' : 'assistant',
          lang: m.language || 'en',
          text: m.content,
          citations: m.citations || [],
          provenance: m.provenance || 'ai_suggested'
        }))
      );
    });
  });

  root.querySelectorAll('[data-conv-del]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      await apiClient.deleteConversation(btn.getAttribute('data-conv-del'));
      store.state.activeConversationId = null;
      await store.refreshFromBackend();
      showToast('Conversation deleted.');
    });
  });

  // Memories Actions
  root.querySelector('#memory-add-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const input = root.querySelector('#memory-input');
    if (!input?.value.trim()) return;
    await apiClient.addMemory('preference', input.value.trim());
    await store.refreshFromBackend();
    showToast('Saved to long-term memory.');
  });

  root.querySelectorAll('[data-mem-del]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      await apiClient.deleteMemory(btn.getAttribute('data-mem-del'));
      await store.refreshFromBackend();
      showToast('Memory removed.');
    });
  });

  // Qdrant RAG Search Test
  root.querySelector('#rag-test-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const q = root.querySelector('#rag-query-input')?.value.trim();
    const box = root.querySelector('#rag-results-box');
    if (!q || !box) return;
    const res = await apiClient.searchRag(q);
    if (!res.chunks?.length) {
      box.innerHTML = '<span class="card-subtitle">No matching chunks indexed in Qdrant yet. Upload a digital PDF first.</span>';
      return;
    }
    box.innerHTML = res.chunks
      .map(
        (c) => `<div class="surface-card surface-card--subtle" style="padding:8px;"><strong>${escapeHtml(c.file_name)}</strong> (score ${c.score})<div class="card-subtitle">${escapeHtml(c.text.slice(0, 140))}...</div></div>`
      )
      .join('');
  });
}
