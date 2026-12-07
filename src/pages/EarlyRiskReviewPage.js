import { escapeHtml } from '../utils/dom.js';
import { renderProvenanceBadge } from '../components/ProvenanceBadge.js';
import { renderSafetyBanner } from '../components/SafetyBanner.js';

export function renderEarlyRiskReviewPage(state) {
  const selectedIds = new Set(state.selectedReviewDocIds || []);

  return `
    ${renderSafetyBanner('critical', 'Innovation 01 organizes patient context and highlights uncertainty for clinician review. RAG medical knowledge retrieval is NOT active in SET 03 (demo reference placeholders shown). Does NOT diagnose cancer or calculate disease probability.')}

    <section class="surface-card">
      <div class="card-header">
        <div>
          <h1 class="card-title" style="font-size:var(--text-xl);">Innovation 01 — Early Risk Review Workflow (SET 03)</h1>
          <p class="card-subtitle">Structured 11-step clinical prep pipeline with explicit RAG integration boundary.</p>
        </div>
        <span class="badge badge--warning">RAG Boundary: Not Configured (Demo Placeholders)</span>
      </div>

      <div class="grid-4" style="margin-block-end:var(--space-5);">
        <div class="surface-card surface-card--sky" style="padding:var(--space-3);">
          <div style="font-size:var(--text-xs);font-weight:700;">1–2. PATIENT &amp; SYMPTOMS</div>
          <div style="font-size:var(--text-sm);margin-block-start:4px;">${state.symptomsAndHistory.length} history/symptom entries</div>
        </div>
        <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
          <div style="font-size:var(--text-xs);font-weight:700;">3–4. DOCS &amp; EXTRACTION</div>
          <div style="font-size:var(--text-sm);margin-block-start:4px;">${selectedIds.size}/${state.documents.length} selected for review</div>
        </div>
        <div class="surface-card surface-card--teal" style="padding:var(--space-3);">
          <div style="font-size:var(--text-xs);font-weight:700;">5–8. RAG PLACEHOLDER</div>
          <div style="font-size:var(--text-sm);margin-block-start:4px;">Phase 3 vector retrieval contract ready</div>
        </div>
        <div class="surface-card surface-card--amber" style="padding:var(--space-3);">
          <div style="font-size:var(--text-xs);font-weight:700;">9–11. CLINICIAN OVERSIGHT</div>
          <div style="font-size:var(--text-sm);margin-block-start:4px;">${state.riskObservations.filter((o) => o.status === 'confirmed').length}/${state.riskObservations.length} confirmed</div>
        </div>
      </div>

      <div class="surface-card surface-card--subtle" style="margin-block-end:var(--space-5);">
        <h2 class="card-title" style="margin-block-end:var(--space-2);">Step 3–4: Select Medical Documents for Case Review</h2>
        <div style="display:flex;flex-direction:column;gap:var(--space-2);">
          ${state.documents
            .map(
              (d) => `
            <label style="display:flex;align-items:center;justify-content:space-between;gap:var(--space-2);padding:var(--space-2);border-radius:var(--radius-sm);background:var(--color-bg-canvas);border:1px solid var(--color-border);cursor:pointer;flex-wrap:wrap;">
              <span style="display:flex;align-items:center;gap:8px;font-size:var(--text-sm);">
                <input type="checkbox" data-review-doc="${escapeHtml(d.id)}" ${selectedIds.has(d.id) ? 'checked' : ''}>
                <strong>${escapeHtml(d.name)}</strong> (${escapeHtml(d.category)})
              </span>
              ${renderProvenanceBadge(d.provenance)}
            </label>`
            )
            .join('')}
        </div>
      </div>

      <div style="display:flex;flex-direction:column;gap:var(--space-4);">
        ${state.riskObservations
          .map(
            (obs) => `
          <article class="surface-card surface-card--subtle">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:var(--space-3);flex-wrap:wrap;margin-block-end:var(--space-2);">
              <h2 class="card-title">${escapeHtml(obs.title)}</h2>
              <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;">
                ${renderProvenanceBadge(obs.provenance)}
                <span class="badge ${obs.status === 'confirmed' ? 'badge--clinician' : obs.status === 'dismissed' ? 'badge--demo' : 'badge--warning'}">
                  Status: ${escapeHtml(obs.status.toUpperCase())}
                </span>
              </div>
            </div>

            <p style="font-size:var(--text-sm);margin-block-end:var(--space-3);">${escapeHtml(obs.summary)}</p>

            <div class="surface-card surface-card--amber" style="padding:var(--space-3);margin-block-end:var(--space-3);">
              <strong style="font-size:var(--text-xs);text-transform:uppercase;">Uncertainty &amp; Missing Information</strong>
              <p style="font-size:var(--text-sm);margin-block-start:2px;">${escapeHtml(obs.uncertainty)}</p>
            </div>

            <details class="disclosure">
              <summary class="disclosure__trigger">
                <span>Supporting Evidence Placeholder (Demo Citation — RAG Scheduled Phase 3)</span>
                <span class="badge badge--evidence">Inspect Reference</span>
              </summary>
              <div class="disclosure__body">
                <p style="font-size:var(--text-sm);font-weight:600;">${escapeHtml(obs.referenceTitle)}</p>
                <p class="card-subtitle" style="margin-block-start:4px;">${escapeHtml(obs.referenceExcerpt)}</p>
              </div>
            </details>

            ${
              obs.clinicianNote
                ? `<p style="font-size:var(--text-sm);margin-block-start:var(--space-3);"><strong>Clinician Note:</strong> ${escapeHtml(obs.clinicianNote)}</p>`
                : ''
            }
          </article>`
          )
          .join('')}
      </div>
    </section>

    <section class="surface-card">
      <div class="card-header">
        <div>
          <h2 class="card-title">Step 9: Suggested Clinical Follow-Up Questions</h2>
          <p class="card-subtitle">For clinician-patient evaluation; see ${state.role === 'clinician' ? '<a href="#/clinical-review">Clinical Review</a>' : 'Clinician View'} for sign-off.</p>
        </div>
      </div>
      <div style="display:flex;flex-direction:column;gap:var(--space-2);">
        ${state.suggestedFollowUps
          .map(
            (fu) => `
          <div class="surface-card surface-card--subtle" style="padding:var(--space-3);display:flex;justify-content:space-between;align-items:center;gap:var(--space-3);flex-wrap:wrap;">
            <div>
              <span class="badge badge--demo" style="margin-inline-end:6px;">${escapeHtml(fu.type)}</span>
              <span style="font-size:var(--text-sm);">${escapeHtml(fu.text)}</span>
            </div>
            ${renderProvenanceBadge(fu.provenance)}
          </div>`
          )
          .join('')}
      </div>
    </section>
  `;
}

export function bindEarlyRiskReviewPage(root, store) {
  root.querySelectorAll('[data-review-doc]').forEach((cb) => {
    cb.addEventListener('change', () => {
      store.toggleSelectedReviewDoc(cb.getAttribute('data-review-doc'));
    });
  });
}
