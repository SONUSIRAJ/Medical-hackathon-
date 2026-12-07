import { escapeHtml, showToast } from '../utils/dom.js';
import { renderProvenanceBadge } from '../components/ProvenanceBadge.js';

export function renderFollowUpPage(state) {
  return `
    <div class="grid-split">
      <section class="surface-card">
        <div class="card-header">
          <div>
            <h1 class="card-title" style="font-size:var(--text-xl);">Follow-up Plan &amp; Clinic Readiness</h1>
            <p class="card-subtitle">Track care-team-approved actions and questions before your appointment.</p>
          </div>
          <span class="badge badge--patient">Upload → Understand → Review → Follow up</span>
        </div>

        <div style="display:flex;flex-direction:column;gap:var(--space-3);">
          ${state.suggestedFollowUps
            .map(
              (fu) => `
            <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
              <div style="display:flex;justify-content:space-between;gap:var(--space-2);flex-wrap:wrap;margin-block-end:4px;">
                <span class="badge badge--demo">${escapeHtml(fu.type)}</span>
                ${renderProvenanceBadge(fu.provenance)}
              </div>
              <p style="font-size:var(--text-sm);">${escapeHtml(fu.text)}</p>
              <div style="font-size:var(--text-xs);color:var(--color-text-muted);margin-block-start:4px;">
                ${fu.approvedByClinician ? 'Approved by care team for patient follow-up' : 'Suggested item — awaiting clinician review'}
              </div>
            </div>`
            )
            .join('')}
        </div>
      </section>

      <section class="surface-card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Care-Team Discharge SMS Preview (Future Integration)</h2>
            <p class="card-subtitle">Simulated reminder log. Live SMS gateway belongs to Phase 4 integration.</p>
          </div>
          <span class="badge badge--warning">Simulated</span>
        </div>

        ${
          state.role === 'clinician'
            ? `
          <form id="sms-sim-form" style="display:flex;flex-direction:column;gap:var(--space-3);margin-block-end:var(--space-4);">
            <div class="field">
              <label class="field__label" for="sms-msg">Reminder Message</label>
              <textarea class="field__textarea" id="sms-msg" rows="2" required>[SUB ROSA Demo] Please complete your follow-up blood test before Friday.</textarea>
            </div>
            <button type="submit" class="btn btn--primary btn--sm">Simulate Care-Team SMS</button>
          </form>`
            : '<p class="card-subtitle" style="margin-block-end:var(--space-3);">Only clinicians/care teams can trigger follow-up SMS reminders.</p>'
        }

        <div style="display:flex;flex-direction:column;gap:var(--space-2);">
          ${state.dischargeSmsLog
            .map(
              (sms) => `
            <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
              <div style="display:flex;justify-content:space-between;font-size:var(--text-xs);color:var(--color-text-muted);">
                <span>To: ${escapeHtml(sms.recipient)}</span>
                <span>${escapeHtml(sms.sentAt)}</span>
              </div>
              <p style="font-size:var(--text-sm);margin-block:4px;">${escapeHtml(sms.message)}</p>
              <span class="badge badge--demo">${escapeHtml(sms.status)}</span>
            </div>`
            )
            .join('')}
        </div>
      </section>
    </div>
  `;
}

export function bindFollowUpPage(root, store) {
  root.querySelector('#sms-sim-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const msg = root.querySelector('#sms-msg')?.value.trim();
    if (!msg) return;
    store.addSimulatedSms(store.getState().patient.phone, msg);
    showToast('Simulated discharge SMS logged (no real SMS sent).');
  });
}
