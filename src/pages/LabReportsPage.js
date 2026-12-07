import { escapeHtml, showToast } from '../utils/dom.js';
import { renderSafetyBanner } from '../components/SafetyBanner.js';
import { apiClient } from '../services/apiClient.js';

const MAX_BYTES = 20 * 1024 * 1024;
const ALLOWED_MIME = new Set(['image/jpeg', 'image/png', 'image/webp', 'application/pdf']);

function _abnormalityBadge(status) {
  switch (status) {
    case 'high':
      return '<span class="badge badge--critical" title="Above reference range">High</span>';
    case 'low':
      return '<span class="badge badge--warning" title="Below reference range">Low</span>';
    case 'normal':
      return '<span class="badge badge--success" title="Within reference range">Normal</span>';
    case 'uncertain':
      return '<span class="badge badge--warning" title="Comparator or uncertain range">Uncertain</span>';
    default:
      return '<span class="badge" title="No reference range in report">Range N/A</span>';
  }
}

function _confidenceBadge(conf, lowConf) {
  const pct = Math.round((Number(conf) || 0) * 100);
  if (lowConf || pct < 65) {
    return `<span class="badge badge--critical" title="Low OCR confidence — review required">${pct}% OCR</span>`;
  }
  if (pct < 85) {
    return `<span class="badge badge--warning">${pct}% OCR</span>`;
  }
  return `<span class="badge badge--success">${pct}% OCR</span>`;
}

export function renderLabReportsPage(state) {
  const isClinician = state.role === 'clinician';
  return `
    ${renderSafetyBanner(
      'default',
      'Laboratory Intelligence extracts structured parameters locally using PaddleOCR and deterministic validation. Missing units or reference ranges are never guessed. Abnormal or low-confidence results require clinician verification.'
    )}

    <section class="surface-card">
      <div class="card-header">
        <div>
          <h1 class="card-title" style="font-size:var(--text-xl);">Laboratory Intelligence</h1>
          <p class="card-subtitle">
            Upload CBC, Glucose/HbA1c, LFT, KFT, Thyroid, Lipid, or Vitamin reports for structured extraction, historical trending, and clinician review.
          </p>
        </div>
        <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;align-items:center;">
          <input type="file" id="lab-upload-input" accept=".jpg,.jpeg,.png,.webp,.pdf" style="display:none;" />
          <button type="button" class="btn btn--primary" id="lab-upload-btn">Upload Lab Report</button>
          <button type="button" class="btn btn--sm" id="lab-refresh-btn">Refresh</button>
        </div>
      </div>

      <div id="lab-upload-status" style="margin-block-start:var(--space-3);display:none;"></div>

      <div class="grid-3" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:var(--space-3);margin-block-start:var(--space-3);">
        <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
          <h2 class="card-title" style="font-size:var(--text-sm);">Supported Formats</h2>
          <p class="card-subtitle" style="margin-block-start:4px;">JPG, PNG, WEBP, or PDF up to <strong>20 MB</strong>.</p>
        </div>
        <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
          <h2 class="card-title" style="font-size:var(--text-sm);">Zero Invented Data</h2>
          <p class="card-subtitle" style="margin-block-start:4px;">Original OCR lines are preserved; missing units or ranges remain blank.</p>
        </div>
        <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
          <h2 class="card-title" style="font-size:var(--text-sm);">Clinician Sign-Off</h2>
          <p class="card-subtitle" style="margin-block-start:4px;">${isClinician ? 'Clinician mode active: you can verify results and approve scans.' : 'Switch to Clinician role to verify results and approve scans.'}</p>
        </div>
      </div>
    </section>

    <section class="surface-card" aria-labelledby="lab-scans-heading">
      <div class="card-header">
        <div>
          <h2 id="lab-scans-heading" class="card-title">Recent Lab Scans</h2>
          <p class="card-subtitle">Select a scan to inspect extracted values, OCR provenance, and verification status.</p>
        </div>
      </div>
      <div id="lab-scans-list">
        <p class="card-subtitle">${state.backendOnline ? 'Loading lab scans…' : 'Connect to local backend to view saved lab scans.'}</p>
      </div>
    </section>

    <section class="surface-card" id="lab-scan-detail-section" style="display:none;" aria-labelledby="lab-detail-heading">
      <div class="card-header">
        <div>
          <h2 id="lab-detail-heading" class="card-title">Extracted Parameters</h2>
          <p class="card-subtitle" id="lab-detail-subtitle"></p>
        </div>
        <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;" id="lab-detail-actions"></div>
      </div>
      <div id="lab-detail-results"></div>
    </section>

    <section class="surface-card" id="lab-history-section" style="display:none;" aria-labelledby="lab-history-heading">
      <div class="card-header">
        <div>
          <h2 id="lab-history-heading" class="card-title">Historical Trend</h2>
          <p class="card-subtitle" id="lab-history-subtitle"></p>
        </div>
        <button type="button" class="btn btn--sm" id="lab-history-close-btn">Close</button>
      </div>
      <div id="lab-history-body"></div>
    </section>
  `;
}

export function bindLabReportsPage(root, store) {
  const fileInput = root.querySelector('#lab-upload-input');
  const uploadBtn = root.querySelector('#lab-upload-btn');
  const refreshBtn = root.querySelector('#lab-refresh-btn');
  const statusEl = root.querySelector('#lab-upload-status');
  const scansListEl = root.querySelector('#lab-scans-list');
  const detailSection = root.querySelector('#lab-scan-detail-section');
  const detailSubtitle = root.querySelector('#lab-detail-subtitle');
  const detailActions = root.querySelector('#lab-detail-actions');
  const detailResults = root.querySelector('#lab-detail-results');
  const historySection = root.querySelector('#lab-history-section');
  const historySubtitle = root.querySelector('#lab-history-subtitle');
  const historyBody = root.querySelector('#lab-history-body');
  const historyCloseBtn = root.querySelector('#lab-history-close-btn');

  let activeScanId = null;

  const isClinician = () => store.getState().role === 'clinician';

  const showStatus = (html, isError = false) => {
    if (!statusEl) return;
    statusEl.style.display = 'block';
    statusEl.innerHTML = `<div class="surface-card surface-card--subtle" style="padding:var(--space-3);border-inline-start:3px solid ${isError ? 'var(--color-critical)' : 'var(--color-teal-600)'};">${html}</div>`;
  };

  const loadHistory = async (testName) => {
    if (!historySection || !historyBody) return;
    historySection.style.display = 'block';
    historySubtitle.textContent = `Chronological measurements for ${testName}`;
    historyBody.innerHTML = '<p class="card-subtitle">Loading history…</p>';

    try {
      const data = await apiClient.getLabResultHistory(testName, 20);
      const rows = data.history || [];
      if (rows.length === 0) {
        historyBody.innerHTML = '<p class="card-subtitle">No historical measurements found for this parameter.</p>';
        return;
      }

      historyBody.innerHTML = `
        <div style="overflow-x:auto;">
          <table class="data-table" style="width:100%;border-collapse:collapse;font-size:var(--text-sm);">
            <thead>
              <tr style="text-align:left;border-bottom:1px solid var(--color-border);">
                <th style="padding:8px;">Date</th>
                <th style="padding:8px;">Value</th>
                <th style="padding:8px;">Unit</th>
                <th style="padding:8px;">Reference Range</th>
                <th style="padding:8px;">Status</th>
                <th style="padding:8px;">OCR</th>
              </tr>
            </thead>
            <tbody>
              ${rows.map((r) => `
                <tr style="border-bottom:1px solid var(--color-border);">
                  <td style="padding:8px;">${escapeHtml(r.collection_date || (r.created_at || '').slice(0, 10) || '—')}</td>
                  <td style="padding:8px;"><strong>${escapeHtml((r.comparator || '') + (r.original_value || ''))}</strong></td>
                  <td style="padding:8px;">${escapeHtml(r.original_unit || '—')}</td>
                  <td style="padding:8px;">${r.reference_low != null && r.reference_high != null ? `${r.reference_low} – ${r.reference_high}` : '—'}</td>
                  <td style="padding:8px;">${_abnormalityBadge(r.abnormality_status)}</td>
                  <td style="padding:8px;">${Math.round((r.ocr_confidence || 0) * 100)}%</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      `;
    } catch (err) {
      historyBody.innerHTML = `<p class="card-subtitle" style="color:var(--color-critical);">Failed to load history: ${escapeHtml(err.message)}</p>`;
    }
  };

  const renderScanDetail = (scan) => {
    if (!detailSection || !detailResults) return;
    activeScanId = scan.id;
    detailSection.style.display = 'block';

    const results = scan.results || [];
    const confPct = Math.round((scan.overall_confidence || 0) * 100);
    detailSubtitle.textContent = `Scan ${scan.id.slice(0, 8)} • ${results.length} parameter(s) • Status: ${scan.verification_status} • Avg OCR: ${confPct}%`;

    if (detailActions) {
      detailActions.innerHTML = isClinician() && scan.verification_status !== 'clinician_verified'
        ? `<button type="button" class="btn btn--primary btn--sm" id="lab-approve-scan-btn">Approve Entire Scan</button>`
        : '';
      detailActions.querySelector('#lab-approve-scan-btn')?.addEventListener('click', async () => {
        try {
          await apiClient.approveLabScan(scan.id, { confirm_uncertain: true, clinician_note: '' });
          showToast('Lab scan approved by clinician.');
          await openScan(scan.id);
          await loadScans();
        } catch (err) {
          showToast(`Approve failed: ${err.message}`);
        }
      });
    }

    if (results.length === 0) {
      detailResults.innerHTML = '<p class="card-subtitle">No structured laboratory parameters were extracted from this scan.</p>';
      return;
    }

    detailResults.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:var(--space-3);">
        ${results.map((r) => {
          const valDisplay = `${r.comparator ? r.comparator + ' ' : ''}${r.original_value ?? ''}`;
          const refDisplay = (r.reference_low != null && r.reference_high != null)
            ? `${r.reference_low} – ${r.reference_high}`
            : (r.reference_text || 'Not provided');
          const reasons = Array.isArray(r.review_reasons) ? r.review_reasons : [];
          return `
            <article class="surface-card surface-card--subtle" style="padding:var(--space-3);border-inline-start:3px solid ${r.review_needed ? 'var(--color-warning, #d97706)' : 'var(--color-teal-600)'};">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:var(--space-2);flex-wrap:wrap;">
                <div>
                  <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
                    <strong>${escapeHtml(r.normalized_test_name || r.canonical_name)}</strong>
                    <span style="font-size:var(--text-base);font-weight:700;">${escapeHtml(valDisplay)} ${escapeHtml(r.original_unit || '')}</span>
                    ${_abnormalityBadge(r.abnormality_status)}
                    ${_confidenceBadge(r.ocr_confidence, r.low_confidence)}
                    ${r.review_needed ? '<span class="badge badge--warning">Review Needed</span>' : '<span class="badge badge--success">Verified</span>'}
                  </div>
                  <div class="card-subtitle" style="margin-block-start:4px;">
                    Ref Range: ${escapeHtml(refDisplay)}
                    ${r.collection_date ? ` • Date: ${escapeHtml(r.collection_date)}` : ''}
                    ${r.lab_name ? ` • Lab: ${escapeHtml(r.lab_name)}` : ''}
                    • Line #${r.source_line_id ?? 0} (Page ${r.page_number ?? 1})
                  </div>
                  <div style="font-size:var(--text-xs);color:var(--color-text-muted);margin-block-start:4px;">
                    Original OCR: <code>${escapeHtml(r.original_ocr_text || r.original_text || '')}</code>
                  </div>
                  ${reasons.length ? `<div style="font-size:var(--text-xs);color:var(--color-warning, #b45309);margin-block-start:2px;">Flags: ${escapeHtml(reasons.join(', '))}</div>` : ''}
                  ${r.clinician_note ? `<div style="font-size:var(--text-xs);margin-block-start:4px;"><strong>Clinician Note:</strong> ${escapeHtml(r.clinician_note)}</div>` : ''}
                </div>
                <div style="display:flex;gap:6px;flex-wrap:wrap;">
                  <button type="button" class="btn btn--sm" data-trend-test="${escapeHtml(r.normalized_test_name || r.canonical_name)}">Trend</button>
                  ${isClinician() && r.id ? `<button type="button" class="btn btn--primary btn--sm" data-verify-id="${escapeHtml(r.id)}">Verify</button>` : ''}
                </div>
              </div>
            </article>
          `;
        }).join('')}
      </div>
    `;

    detailResults.querySelectorAll('[data-trend-test]').forEach((btn) => {
      btn.addEventListener('click', () => loadHistory(btn.getAttribute('data-trend-test')));
    });

    detailResults.querySelectorAll('[data-verify-id]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const resultId = btn.getAttribute('data-verify-id');
        try {
          await apiClient.verifyLabResult(resultId, {});
          showToast('Lab result marked as clinician-verified.');
          if (activeScanId) await openScan(activeScanId);
        } catch (err) {
          showToast(`Verification failed: ${err.message}`);
        }
      });
    });
  };

  const openScan = async (scanId) => {
    try {
      const scan = await apiClient.getLabScan(scanId);
      renderScanDetail(scan);
    } catch (err) {
      showToast(`Could not load scan: ${err.message}`);
    }
  };

  const loadScans = async () => {
    if (!scansListEl) return;
    if (!store.getState().backendOnline) {
      scansListEl.innerHTML = '<p class="card-subtitle">Backend offline — connect to local FastAPI server to manage lab scans.</p>';
      return;
    }
    try {
      const data = await apiClient.listLabScans(20, 0);
      const scans = data.scans || [];
      if (scans.length === 0) {
        scansListEl.innerHTML = '<p class="card-subtitle">No lab scans yet. Click <strong>Upload Lab Report</strong> above to process your first report.</p>';
        return;
      }

      scansListEl.innerHTML = `
        <div style="display:flex;flex-direction:column;gap:var(--space-2);">
          ${scans.map((s) => `
            <article class="surface-card surface-card--subtle" style="padding:var(--space-3);display:flex;justify-content:space-between;align-items:center;gap:var(--space-2);flex-wrap:wrap;">
              <div>
                <strong>Scan ${escapeHtml(s.id.slice(0, 8))}</strong>
                <span class="badge ${s.verification_status === 'clinician_verified' ? 'badge--success' : 'badge--warning'}" style="margin-inline-start:6px;">
                  ${escapeHtml(s.verification_status)}
                </span>
                <div class="card-subtitle" style="margin-block-start:2px;">
                  ${s.results_count ?? 0} parameter(s) • ${s.pages_processed ?? 1} page(s) • Avg OCR: ${Math.round((s.overall_confidence || 0) * 100)}% • ${escapeHtml((s.created_at || '').slice(0, 19).replace('T', ' '))}
                </div>
              </div>
              <button type="button" class="btn btn--sm" data-open-scan="${escapeHtml(s.id)}">Inspect Results</button>
            </article>
          `).join('')}
        </div>
      `;

      scansListEl.querySelectorAll('[data-open-scan]').forEach((btn) => {
        btn.addEventListener('click', () => openScan(btn.getAttribute('data-open-scan')));
      });
    } catch (err) {
      scansListEl.innerHTML = `<p class="card-subtitle" style="color:var(--color-critical);">Failed to load scans: ${escapeHtml(err.message)}</p>`;
    }
  };

  uploadBtn?.addEventListener('click', () => fileInput?.click());
  refreshBtn?.addEventListener('click', loadScans);
  historyCloseBtn?.addEventListener('click', () => {
    if (historySection) historySection.style.display = 'none';
  });

  fileInput?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    fileInput.value = '';

    if (file.size > MAX_BYTES) {
      showStatus('File exceeds 20 MB limit.', true);
      return;
    }
    if (file.type && !ALLOWED_MIME.has(file.type)) {
      showStatus(`Unsupported file type (${escapeHtml(file.type)}). Use JPG, PNG, WEBP, or PDF.`, true);
      return;
    }

    showStatus(`Processing <strong>${escapeHtml(file.name)}</strong> through local OCR &amp; laboratory validation…`);
    try {
      const result = await apiClient.scanLabReport(file);
      showStatus(
        `Processed <strong>${escapeHtml(file.name)}</strong>: extracted <strong>${result.results_count ?? 0}</strong> parameter(s) across ${result.pages_processed ?? 1} page(s).`
      );
      showToast(`Lab report processed (${result.results_count ?? 0} results).`);
      await loadScans();
      if (result.scan_id) {
        await openScan(result.scan_id);
      }
    } catch (err) {
      showStatus(`Upload/scan failed: ${escapeHtml(err.message)}`, true);
      showToast(`Lab scan error: ${err.message}`);
    }
  });

  loadScans();
}
