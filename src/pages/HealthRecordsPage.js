import { escapeHtml } from '../utils/dom.js';
import { renderProvenanceBadge } from '../components/ProvenanceBadge.js';

export function renderHealthRecordsPage(state) {
  const timelineItems = [
    ...state.symptomsAndHistory.map((s) => ({
      date: s.date,
      category: 'Symptom / History',
      title: s.title,
      detail: `${s.duration} • Severity: ${s.severity}. ${s.notes}`,
      provenance: s.provenance
    })),
    ...state.documents.map((d) => ({
      date: d.uploadedAt,
      category: d.category,
      title: d.name,
      detail: d.summary,
      provenance: d.provenance
    })),
    ...state.reviewHistory.map((r) => ({
      date: r.timestamp.slice(0, 10),
      category: 'Clinician Review',
      title: r.actor,
      detail: r.action,
      provenance: r.provenance
    }))
  ].sort((a, b) => b.date.localeCompare(a.date));

  return `
    <section class="surface-card">
      <div class="card-header">
        <div>
          <h1 class="card-title" style="font-size:var(--text-xl);">Chronological Health Records Timeline</h1>
          <p class="card-subtitle">Unites patient history, uploaded documents, and clinician notes with source provenance.</p>
        </div>
        <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;" role="group" aria-label="Filter timeline">
          <button type="button" class="tab-btn is-active" data-rec-filter="all">All (${timelineItems.length})</button>
          <button type="button" class="tab-btn" data-rec-filter="Symptom">Symptoms</button>
          <button type="button" class="tab-btn" data-rec-filter="Report">Reports &amp; Rx</button>
          <button type="button" class="tab-btn" data-rec-filter="Clinician">Clinician</button>
        </div>
      </div>

      <div class="timeline" id="records-timeline">
        ${timelineItems
          .map(
            (item) => `
          <article class="timeline-item surface-card surface-card--subtle" data-rec-category="${escapeHtml(item.category)}" style="padding:var(--space-4);">
            <div style="display:flex;justify-content:space-between;gap:var(--space-2);flex-wrap:wrap;margin-block-end:6px;">
              <div style="display:flex;align-items:center;gap:var(--space-2);flex-wrap:wrap;">
                <span class="badge badge--demo">${escapeHtml(item.date)}</span>
                <span class="badge badge--patient">${escapeHtml(item.category)}</span>
                ${renderProvenanceBadge(item.provenance)}
              </div>
            </div>
            <h2 class="card-title" style="font-size:var(--text-base);">${escapeHtml(item.title)}</h2>
            <p class="card-subtitle" style="margin-block-start:4px;">${escapeHtml(item.detail)}</p>
          </article>`
          )
          .join('')}
      </div>
    </section>
  `;
}

export function bindHealthRecordsPage(root) {
  const buttons = root.querySelectorAll('[data-rec-filter]');
  const items = root.querySelectorAll('#records-timeline .timeline-item');

  buttons.forEach((btn) => {
    btn.addEventListener('click', () => {
      buttons.forEach((b) => b.classList.remove('is-active'));
      btn.classList.add('is-active');
      const filter = btn.getAttribute('data-rec-filter');
      items.forEach((el) => {
        const cat = el.getAttribute('data-rec-category') || '';
        const match =
          filter === 'all' ||
          (filter === 'Report' && (cat.includes('Report') || cat.includes('Prescription') || cat.includes('Scan'))) ||
          cat.includes(filter);
        el.hidden = !match;
      });
    });
  });
}
