import { escapeHtml, showToast } from '../utils/dom.js';
import { renderProvenanceBadge } from '../components/ProvenanceBadge.js';
import { apiClient } from '../services/apiClient.js';

export function renderSymptomsHistoryPage(state) {
  return `
    <div class="grid-split">
      <section class="surface-card" aria-labelledby="symptom-wizard-heading">
        <div class="card-header">
          <div>
            <h1 id="symptom-wizard-heading" class="card-title" style="font-size:var(--text-xl);">Symptoms &amp; Medical History Intake</h1>
            <p class="card-subtitle">Guided multi-step intake with missing-context nudges (non-diagnostic).</p>
          </div>
          ${renderProvenanceBadge('patient_provided')}
        </div>

        <div class="tab-bar" role="tablist" aria-label="Intake steps" style="margin-block-end:var(--space-4);">
          <button type="button" class="tab-btn is-active" data-step-tab="1">1. Symptom Details</button>
          <button type="button" class="tab-btn" data-step-tab="2">2. Context &amp; Completeness</button>
          <button type="button" class="tab-btn" data-step-tab="3">3. Confirm &amp; Save</button>
        </div>

        <form id="symptom-wizard-form" novalidate>
          <div data-step-panel="1" class="form-grid">
            <div class="field field--full">
              <label class="field__label" for="sym-title">Primary Symptom or History Event</label>
              <input class="field__input" id="sym-title" name="title" placeholder="e.g., Afternoon dizziness or persistent cough" required>
            </div>
            <div class="field">
              <label class="field__label" for="sym-duration">Duration</label>
              <input class="field__input" id="sym-duration" name="duration" placeholder="e.g., 5 days" required>
            </div>
            <div class="field">
              <label class="field__label" for="sym-severity">Self-Assessed Severity</label>
              <select class="field__select" id="sym-severity" name="severity">
                <option value="Mild">Mild</option>
                <option value="Moderate">Moderate</option>
                <option value="Severe — Seek Urgent Care if Acute">Severe (discuss promptly)</option>
              </select>
            </div>
            <div class="field field--full" style="align-items:flex-end;">
              <button type="button" class="btn btn--primary" data-step-next="2">Next: Context Check →</button>
            </div>
          </div>

          <div data-step-panel="2" class="form-grid" hidden>
            <div class="field field--full">
              <label class="field__label" for="sym-notes">Triggers, Relief Factors, or Associated Notes</label>
              <textarea class="field__textarea" id="sym-notes" name="notes" rows="3" placeholder="e.g., Worse on exertion; no fever"></textarea>
            </div>
            <div class="field field--full surface-card surface-card--amber" style="padding:var(--space-3);">
              <strong style="font-size:var(--text-sm);">Completeness Check:</strong>
              <span style="font-size:var(--text-xs);">Include start date, whether symptoms changed over time, and any medicines already taken so your clinician has full context.</span>
            </div>
            <div class="field field--full" style="flex-direction:row;justify-content:space-between;">
              <button type="button" class="btn" data-step-next="1">← Back</button>
              <button type="button" class="btn btn--primary" data-step-next="3">Review Entry →</button>
            </div>
          </div>

          <div data-step-panel="3" hidden>
            <div class="surface-card surface-card--subtle" id="sym-preview-box" style="margin-block-end:var(--space-4);"></div>
            <div style="display:flex;justify-content:space-between;">
              <button type="button" class="btn" data-step-next="2">← Edit</button>
              <button type="submit" class="btn btn--teal">Save to Health Record</button>
            </div>
          </div>
        </form>
      </section>

      <section class="surface-card" aria-labelledby="logged-symptoms-heading">
        <div class="card-header">
          <h2 id="logged-symptoms-heading" class="card-title">Logged Symptoms &amp; History (${state.symptomsAndHistory.length})</h2>
          ${renderProvenanceBadge('patient_provided')}
        </div>
        <div style="display:flex;flex-direction:column;gap:var(--space-3);">
          ${state.symptomsAndHistory
            .map(
              (item) => `
            <article class="surface-card surface-card--subtle" style="padding:var(--space-3);">
              <div style="display:flex;justify-content:space-between;gap:var(--space-2);flex-wrap:wrap;">
                <strong style="font-size:var(--text-sm);">${escapeHtml(item.title)}</strong>
                <span class="badge badge--warning">${escapeHtml(item.severity)}</span>
              </div>
              <div class="card-subtitle">${escapeHtml(item.date)} • Duration: ${escapeHtml(item.duration)}</div>
              <p style="font-size:var(--text-sm);margin-block-start:4px;">${escapeHtml(item.notes || 'No extra notes provided.')}</p>
            </article>`
            )
            .join('')}
        </div>
      </section>
    </div>
  `;
}

export function bindSymptomsHistoryPage(root, store) {
  const form = root.querySelector('#symptom-wizard-form');
  if (!form) return;

  const setStep = (step) => {
    root.querySelectorAll('[data-step-tab]').forEach((t) => {
      t.classList.toggle('is-active', t.getAttribute('data-step-tab') === String(step));
    });
    root.querySelectorAll('[data-step-panel]').forEach((p) => {
      p.hidden = p.getAttribute('data-step-panel') !== String(step);
    });
    if (String(step) === '3') {
      const fd = new FormData(form);
      const box = root.querySelector('#sym-preview-box');
      if (box) {
        box.innerHTML = `
          <p><strong>Symptom:</strong> ${escapeHtml(fd.get('title') || '(Not entered)')}</p>
          <p><strong>Duration:</strong> ${escapeHtml(fd.get('duration') || '(Not entered)')}</p>
          <p><strong>Severity:</strong> ${escapeHtml(fd.get('severity'))}</p>
          <p><strong>Notes:</strong> ${escapeHtml(fd.get('notes') || 'None')}</p>
        `;
      }
    }
  };

  root.querySelectorAll('[data-step-tab], [data-step-next]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = btn.getAttribute('data-step-tab') || btn.getAttribute('data-step-next');
      if (target !== '1') {
        const title = form.querySelector('#sym-title')?.value.trim();
        const dur = form.querySelector('#sym-duration')?.value.trim();
        if (!title || !dur) {
          showToast('Please enter both symptom title and duration before continuing.');
          setStep(1);
          return;
        }
      }
      setStep(target);
    });
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(form);
    const title = String(fd.get('title') || '').trim();
    const duration = String(fd.get('duration') || '').trim();
    if (!title || !duration) {
      showToast('Symptom title and duration are required.');
      return;
    }
    const payload = {
      title,
      duration,
      severity: String(fd.get('severity') || 'Mild'),
      notes: String(fd.get('notes') || '').trim()
    };
    if (store.getState().backendOnline) {
      const res = await apiClient.addSymptom(payload);
      store.addSymptomEntry(res.entry);
    } else {
      store.addSymptomEntry({
        id: `sym-${Date.now()}`,
        date: new Date().toISOString().slice(0, 10),
        ...payload,
        provenance: 'patient_provided'
      });
    }
    showToast('Symptom entry saved to unified patient record.');
  });
}
