import { escapeHtml, showToast } from '../utils/dom.js';
import { renderProvenanceBadge } from '../components/ProvenanceBadge.js';
import { renderSafetyBanner } from '../components/SafetyBanner.js';
import { apiClient } from '../services/apiClient.js';

export function renderClinicalReviewPage(state) {
  if (state.role !== 'clinician') {
    return `
      <section class="empty-state">
        <span class="badge badge--critical">Clinician-Only Workspace</span>
        <h1 class="card-title" style="font-size:var(--text-xl);">Access Restricted in Patient View</h1>
        <p class="card-subtitle" style="max-inline-size:480px;">
          Clinical sign-off, observation override, and clinician review history are hidden from ordinary patient views. Switch to <strong>Clinician</strong> in the left sidebar role toggle to demonstrate this workspace.
        </p>
        <a href="#/overview" class="btn btn--primary">Return to Patient Overview</a>
      </section>
    `;
  }

  return `
    ${renderSafetyBanner('default', 'Clinician Oversight Mode (Demo): Review organized patient context, missing records, and AI observations before confirming next steps.')}

    <div class="grid-split">
      <section class="surface-card" aria-labelledby="clinician-eval-heading">
        <div class="card-header">
          <div>
            <h1 id="clinician-eval-heading" class="card-title" style="font-size:var(--text-xl);">Clinician Observation Review</h1>
            <p class="card-subtitle">Patient: ${escapeHtml(state.patient.fullName)} (${escapeHtml(state.patient.age)}y, ${escapeHtml(state.patient.sex)})</p>
          </div>
          ${renderProvenanceBadge('clinician_confirmed')}
        </div>

        <div style="display:flex;flex-direction:column;gap:var(--space-4);">
          ${state.riskObservations
            .map(
              (obs) => `
            <article class="surface-card surface-card--subtle">
              <div style="display:flex;justify-content:space-between;gap:var(--space-2);flex-wrap:wrap;margin-block-end:6px;">
                <strong style="font-size:var(--text-base);">${escapeHtml(obs.title)}</strong>
                ${renderProvenanceBadge(obs.provenance)}
              </div>
              <p style="font-size:var(--text-sm);margin-block-end:6px;">${escapeHtml(obs.summary)}</p>
              <p style="font-size:var(--text-xs);color:var(--color-warning);margin-block-end:var(--space-3);"><strong>Uncertainty:</strong> ${escapeHtml(obs.uncertainty)}</p>

              <div class="field" style="margin-block-end:var(--space-3);">
                <label class="field__label" for="note-${escapeHtml(obs.id)}">Clinician Evaluation Note</label>
                <input class="field__input" id="note-${escapeHtml(obs.id)}" value="${escapeHtml(obs.clinicianNote)}" placeholder="Add clinical rationale or next test order...">
              </div>

              <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;align-items:center;">
                <button type="button" class="btn btn--teal btn--sm" data-obs-action="confirmed" data-obs-id="${escapeHtml(obs.id)}">Confirm for Follow-up</button>
                <button type="button" class="btn btn--sm" data-obs-action="dismissed" data-obs-id="${escapeHtml(obs.id)}">Dismiss Flag</button>
                <span class="badge badge--demo">Current: ${escapeHtml(obs.status)}</span>
              </div>
            </article>`
            )
            .join('')}
        </div>
      </section>

      <div style="display:flex;flex-direction:column;gap:var(--space-5);">
        <section class="surface-card">
          <div class="card-header">
            <h2 class="card-title">Approve Next Steps &amp; Clinic Tests</h2>
          </div>
          <form id="clinician-plan-form" style="display:flex;gap:var(--space-2);margin-block-end:var(--space-4);">
            <label for="new-plan-input" class="sr-only">Add clinician next step</label>
            <input id="new-plan-input" class="field__input" placeholder="Add clinician-confirmed next step..." required>
            <button type="submit" class="btn btn--primary btn--sm">Add</button>
          </form>
          <div style="display:flex;flex-direction:column;gap:var(--space-2);">
            ${state.suggestedFollowUps
              .map(
                (fu) => `
              <label class="surface-card surface-card--subtle" style="padding:var(--space-3);display:flex;align-items:flex-start;gap:var(--space-2);cursor:pointer;">
                <input type="checkbox" data-toggle-fu="${escapeHtml(fu.id)}" ${fu.approvedByClinician ? 'checked' : ''} style="margin-block-start:3px;">
                <span style="font-size:var(--text-sm);flex:1;">${escapeHtml(fu.text)}</span>
                ${renderProvenanceBadge(fu.provenance)}
              </label>`
              )
              .join('')}
          </div>
        </section>

        <section class="surface-card">
          <div class="card-header">
            <h2 class="card-title">Clinician Audit History</h2>
          </div>
          <div style="display:flex;flex-direction:column;gap:var(--space-2);">
            ${state.reviewHistory
              .map(
                (rev) => `
              <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
                <div style="font-size:var(--text-xs);color:var(--color-text-muted);">${escapeHtml(rev.timestamp)} • ${escapeHtml(rev.actor)}</div>
                <div style="font-size:var(--text-sm);margin-block-start:2px;">${escapeHtml(rev.action)}</div>
              </div>`
              )
              .join('')}
          </div>
        </section>
      </div>
    </div>
  `;
}

export function bindClinicalReviewPage(root, store) {
  root.querySelectorAll('[data-obs-action]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const obsId = btn.getAttribute('data-obs-id');
      const action = btn.getAttribute('data-obs-action');
      const note = root.querySelector(`#note-${obsId}`)?.value || '';
      if (store.getState().backendOnline) {
        await apiClient.reviewObservation(obsId, { status: action, clinicianNote: note });
      }
      store.updateObservationDecision(obsId, action, note);
      showToast(`Observation marked as ${action} by clinician.`);
    });
  });

  root.querySelectorAll('[data-toggle-fu]').forEach((cb) => {
    cb.addEventListener('change', () => {
      store.toggleFollowUpApproval(cb.getAttribute('data-toggle-fu'));
      showToast('Follow-up approval updated.');
    });
  });

  root.querySelector('#clinician-plan-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const input = root.querySelector('#new-plan-input');
    if (input?.value.trim()) {
      if (store.getState().backendOnline) {
        await apiClient.addFollowUp(input.value.trim());
      }
      store.addFollowUpNote(input.value);
      showToast('Added clinician-confirmed next step.');
    }
  });
}
