import { escapeHtml, renderTrendChartSvg } from '../utils/dom.js';
import { renderProvenanceBadge } from '../components/ProvenanceBadge.js';
import { renderSafetyBanner } from '../components/SafetyBanner.js';

export function renderDashboardPage(state) {
  const pendingObs = state.riskObservations.filter((o) => o.status === 'pending').length;
  const retryDocs = state.documents.filter((d) => d.status === 'needs_retry').length;
  const latestHr = state.rppgMeasurements[0];

  const steps = [
    { key: 'upload', title: '1. Upload', detail: `${state.documents.length} files added`, route: 'documents', done: true },
    { key: 'understand', title: '2. Understand', detail: `${state.documents.filter((d) => d.status === 'processed').length} parsed (demo)`, route: 'early-risk', done: true },
    { key: 'review', title: '3. Review', detail: `${pendingObs} pending clinician check`, route: state.role === 'clinician' ? 'clinical-review' : 'early-risk', current: state.caseStage === 'review', done: pendingObs === 0 },
    { key: 'followup', title: '4. Follow up', detail: `${state.suggestedFollowUps.filter((f) => f.approvedByClinician).length} next steps ready`, route: 'follow-up', current: state.caseStage === 'followup', done: false }
  ];

  const welcomeName = state.role === 'clinician' ? state.clinicianUser.fullName : state.patient.fullName;

  return `
    ${renderSafetyBanner()}

    <section class="surface-card surface-card--teal" aria-labelledby="hub-welcome-title">
      <div class="card-header" style="margin-block-end:var(--space-3);">
        <div>
          <span class="badge badge--demo">SUB ROSA Health Hub • Demo Workspace</span>
          <h1 id="hub-welcome-title" style="font-size:var(--text-2xl);margin-block-start:var(--space-2);">
            Welcome back, ${escapeHtml(welcomeName)}
          </h1>
          <p class="card-subtitle">
            ${
              state.role === 'clinician'
                ? `Reviewing synthetic patient case ${escapeHtml(state.patient.id)} — organized records, uncertainty alerts, and clinician sign-off.`
                : 'Your connected medical workspace: organize records, prepare for clinic visits, and run contactless pulse checks.'
            }
          </p>
        </div>
        <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;">
          <a href="#/symptoms" class="btn btn--primary btn--sm">Update Symptoms</a>
          <a href="#/rppg-scanner" class="btn btn--teal btn--sm">Check Pulse (Pulse Studio)</a>
        </div>
      </div>

      <div class="workflow-rail" role="list" aria-label="Care workflow progress">
        ${steps
          .map(
            (s) => `
          <a href="#/${s.route}" role="listitem" class="workflow-step ${s.done ? 'is-done' : ''} ${s.current ? 'is-current' : ''}">
            <span style="font-size:var(--text-sm);font-weight:700;color:var(--color-navy-900);">${escapeHtml(s.title)}</span>
            <span style="font-size:var(--text-xs);color:var(--color-text-secondary);">${escapeHtml(s.detail)}</span>
          </a>`
          )
          .join('')}
      </div>
    </section>

    <section class="grid-4" aria-label="Key workspace indicators">
      <a href="#/documents" class="surface-card is-interactive">
        <div class="card-subtitle">Medical Documents</div>
        <div style="font-size:var(--text-2xl);font-weight:700;margin-block:4px;">${state.documents.length}</div>
        <span class="badge ${retryDocs > 0 ? 'badge--warning' : 'badge--evidence'}">${retryDocs > 0 ? `${retryDocs} needs re-upload` : 'All readable'}</span>
      </a>

      <a href="#/early-risk" class="surface-card is-interactive">
        <div class="card-subtitle">Early Risk Observations</div>
        <div style="font-size:var(--text-2xl);font-weight:700;margin-block:4px;">${state.riskObservations.length}</div>
        <span class="badge badge--warning">${pendingObs} awaiting clinician review</span>
      </a>

      <a href="#/rppg-scanner" class="surface-card is-interactive">
        <div class="card-subtitle">Latest rPPG Estimate</div>
        <div style="font-size:var(--text-2xl);font-weight:700;margin-block:4px;">${latestHr ? `${escapeHtml(latestHr.bpm)} BPM*` : '—'}</div>
        <span class="badge badge--demo">${latestHr ? escapeHtml(latestHr.sqi) : 'No checks yet'}</span>
      </a>

      <a href="#/follow-up" class="surface-card is-interactive">
        <div class="card-subtitle">Follow-Up Actions</div>
        <div style="font-size:var(--text-2xl);font-weight:700;margin-block:4px;">${state.suggestedFollowUps.length}</div>
        <span class="badge badge--patient">Care-team guided</span>
      </a>
    </section>

    <div class="grid-split">
      <section class="surface-card" aria-labelledby="recent-docs-heading">
        <div class="card-header">
          <div>
            <h2 id="recent-docs-heading" class="card-title">Recent Medical Documents &amp; Gaps</h2>
            <p class="card-subtitle">Source files linked to extracted summaries and missing-context flags.</p>
          </div>
          <a href="#/documents" class="btn btn--sm">Manage Files</a>
        </div>
        <div style="display:flex;flex-direction:column;gap:var(--space-3);">
          ${state.documents
            .slice(0, 3)
            .map(
              (doc) => `
            <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
              <div style="display:flex;justify-content:space-between;gap:var(--space-2);flex-wrap:wrap;">
                <strong style="font-size:var(--text-sm);">${escapeHtml(doc.name)}</strong>
                <span class="badge ${doc.status === 'processed' ? 'badge--evidence' : 'badge--warning'}">
                  ${doc.status === 'processed' ? 'Parsed (Demo)' : 'Low Clarity — Retry'}
                </span>
              </div>
              <p class="card-subtitle" style="margin-block:4px;">${escapeHtml(doc.summary)}</p>
              <div style="display:flex;gap:var(--space-2);align-items:center;flex-wrap:wrap;">
                ${renderProvenanceBadge(doc.provenance)}
                <span style="font-size:var(--text-xs);color:var(--color-warning);">Gap: ${escapeHtml(doc.missingNote)}</span>
              </div>
            </div>`
            )
            .join('')}
        </div>
      </section>

      <section class="surface-card" aria-labelledby="hr-trend-heading">
        <div class="card-header">
          <div>
            <h2 id="hr-trend-heading" class="card-title">Logged rPPG Pulse Trend (Demo)</h2>
            <p class="card-subtitle">Isolated Innovation 02 readings. *Estimate only; validate with clinical device.</p>
          </div>
          <a href="#/rppg-scanner" class="btn btn--sm">New Check</a>
        </div>
        ${renderTrendChartSvg(state.rppgMeasurements)}
        <div style="margin-block-start:var(--space-3);display:flex;justify-content:space-between;font-size:var(--text-xs);color:var(--color-text-muted);">
          <span>Showing ${state.rppgMeasurements.length} logged demo checks</span>
          <a href="#/records">View full timeline →</a>
        </div>
      </section>
    </div>

    <section class="surface-card" aria-labelledby="activity-followup-heading">
      <div class="card-header">
        <div>
          <h2 id="activity-followup-heading" class="card-title">Pending Information &amp; Follow-up Reminders</h2>
          <p class="card-subtitle">Clarifying gaps to resolve before or during clinical review.</p>
        </div>
        <a href="#/follow-up" class="btn btn--sm">All Reminders</a>
      </div>
      <div class="grid-3">
        ${state.suggestedFollowUps
          .slice(0, 3)
          .map(
            (fu) => `
          <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
            <div style="display:flex;justify-content:space-between;gap:var(--space-2);margin-block-end:6px;">
              <span class="badge badge--demo">${escapeHtml(fu.type)}</span>
              ${renderProvenanceBadge(fu.provenance)}
            </div>
            <p style="font-size:var(--text-sm);">${escapeHtml(fu.text)}</p>
          </div>`
          )
          .join('')}
      </div>
    </section>
  `;
}
