import { escapeHtml, showToast } from '../utils/dom.js';
import { renderProvenanceBadge } from '../components/ProvenanceBadge.js';
import { renderSafetyBanner } from '../components/SafetyBanner.js';
import { apiClient } from '../services/apiClient.js';

export function renderMedicalReportsPage(state) {
  return `
    ${renderSafetyBanner()}

    <section class="surface-card">
      <div class="card-header">
        <div>
          <h1 class="card-title" style="font-size:var(--text-xl);">Medical Report Generation (PDF &amp; Print)</h1>
          <p class="card-subtitle">Distinguishes patient-provided, machine-extracted, AI-suggested, and clinician-confirmed sections.</p>
        </div>
        <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;">
          <button type="button" class="btn btn--primary btn--sm" id="download-pdf-btn">Download PDF Report</button>
          <button type="button" class="btn btn--sm" id="print-summary-btn">Print View</button>
          <button type="button" class="btn btn--sm" id="export-json-btn">Export JSON</button>
        </div>
      </div>

      <article class="surface-card surface-card--subtle" id="printable-summary-sheet">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;border-block-end:1px solid var(--color-border);padding-block-end:var(--space-3);margin-block-end:var(--space-4);flex-wrap:wrap;gap:var(--space-2);">
          <div>
            <strong style="font-size:var(--text-lg);color:var(--color-navy-900);">SUB ROSA — Pre-Visit Summary Sheet</strong>
            <div class="card-subtitle">Patient: ${escapeHtml(state.patient.fullName)} • ID: ${escapeHtml(state.patient.id)} • Age/Sex: ${escapeHtml(state.patient.age)} / ${escapeHtml(state.patient.sex)}</div>
          </div>
          <span class="badge badge--demo">Generated ${new Date().toISOString().slice(0, 10)}</span>
        </div>

        <h2 class="card-title" style="margin-block-end:var(--space-2);">1. Patient-Provided Symptoms &amp; History ${renderProvenanceBadge('patient_provided')}</h2>
        <ul style="padding-inline-start:1.25rem;margin-block-end:var(--space-4);font-size:var(--text-sm);">
          ${state.symptomsAndHistory
            .map((s) => `<li><strong>${escapeHtml(s.title)}</strong> (${escapeHtml(s.duration)}, ${escapeHtml(s.severity)}) — ${escapeHtml(s.notes)}</li>`)
            .join('')}
        </ul>

        <h2 class="card-title" style="margin-block-end:var(--space-2);">2. Extracted Document Summaries &amp; Uncertainty ${renderProvenanceBadge('extracted')}</h2>
        <ul style="padding-inline-start:1.25rem;margin-block-end:var(--space-4);font-size:var(--text-sm);">
          ${state.documents
            .map((d) => `<li><strong>${escapeHtml(d.name)}:</strong> ${escapeHtml(d.summary)} <em>(Gap: ${escapeHtml(d.missingNote)})</em></li>`)
            .join('')}
        </ul>

        <h2 class="card-title" style="margin-block-end:var(--space-2);">3. Review Observations &amp; Clinician Sign-Off Status</h2>
        <div style="display:flex;flex-direction:column;gap:var(--space-2);margin-block-end:var(--space-4);">
          ${state.riskObservations
            .map(
              (o) => `
            <div style="display:flex;justify-content:space-between;gap:var(--space-2);flex-wrap:wrap;font-size:var(--text-sm);">
              <span>• ${escapeHtml(o.title)} — Status: <strong>${escapeHtml(o.status)}</strong></span>
              ${renderProvenanceBadge(o.provenance)}
            </div>`
            )
            .join('')}
        </div>

        <p style="font-size:var(--text-xs);color:var(--color-critical);border-block-start:1px solid var(--color-border);padding-block-start:var(--space-3);">
          Disclaimer: Prototype decision-support summary only. Does not constitute a medical diagnosis or replace qualified clinical judgment.
        </p>
      </article>
    </section>
  `;
}

export function bindMedicalReportsPage(root, store) {
  root.querySelector('#print-summary-btn')?.addEventListener('click', () => window.print());

  root.querySelector('#download-pdf-btn')?.addEventListener('click', async () => {
    if (!store.getState().backendOnline) {
      showToast('Python PDF service offline — opening browser Print-to-PDF.');
      window.print();
      return;
    }
    try {
      const blob = await apiClient.downloadSummaryPdf();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `SUB_ROSA_Summary_${store.getState().patient.id}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
      showToast('Downloaded ReportLab PDF summary.');
    } catch (err) {
      showToast(`PDF export error: ${err.message}`);
    }
  });

  root.querySelector('#export-json-btn')?.addEventListener('click', () => {
    const s = store.getState();
    const payload = {
      generatedAt: new Date().toISOString(),
      disclaimer: 'Demo export — synthetic data only, non-diagnostic',
      patient: s.patient,
      symptomsAndHistory: s.symptomsAndHistory,
      documents: s.documents,
      prescriptions: s.prescriptions,
      riskObservations: s.riskObservations,
      rppgMeasurements: s.rppgMeasurements
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `SUB_ROSA_Summary_${s.patient.id}_DEMO.json`;
    a.click();
    URL.revokeObjectURL(url);
    showToast('Exported JSON summary.');
  });
}
