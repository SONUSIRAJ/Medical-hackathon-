import { escapeHtml, showToast } from '../utils/dom.js';
import { renderSafetyBanner } from '../components/SafetyBanner.js';
import { PrescriptionScannerModal } from '../components/PrescriptionScannerModal.js';
import { apiClient } from '../services/apiClient.js';

export function renderPrescriptionScannerPage(state) {
  return `
    ${renderSafetyBanner('default', 'Prescription Scanner uses local on-device OCR (PaddleOCR) and local AI extraction. Extracted medicines are never auto-approved and must be verified by a qualified clinician.')}

    <section class="surface-card">
      <div class="card-header">
        <div>
          <h1 class="card-title" style="font-size:var(--text-xl);">Prescription Scanner</h1>
          <p class="card-subtitle">
            Upload or photograph a prescription to extract medicine names, strengths, dosages, and instructions locally on your device.
          </p>
        </div>
        <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;">
          <button type="button" class="btn btn--primary" id="scanner-page-upload-btn">Upload Prescription</button>
          <button type="button" class="btn btn--teal" id="scanner-page-camera-btn">Take Photo</button>
          <a href="#/prescriptions" class="btn">View Prescription Summary</a>
        </div>
      </div>

      <div class="grid-3" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:var(--space-3);margin-block-start:var(--space-3);">
        <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
          <h2 class="card-title" style="font-size:var(--text-sm);">Supported Formats &amp; Limit</h2>
          <p class="card-subtitle" style="margin-block-start:4px;">JPG, PNG, WEBP, or PDF up to <strong>10 MB</strong>.</p>
        </div>
        <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
          <h2 class="card-title" style="font-size:var(--text-sm);">Local-First Privacy</h2>
          <p class="card-subtitle" style="margin-block-start:4px;">Processed locally with OpenCV, PaddleOCR, and local Qwen AI. Zero cloud uploads.</p>
        </div>
        <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
          <h2 class="card-title" style="font-size:var(--text-sm);">Clinician Verification</h2>
          <p class="card-subtitle" style="margin-block-start:4px;">Patients can review &amp; correct fields, but only clinicians can approve prescriptions.</p>
        </div>
      </div>
    </section>

    <section class="surface-card" aria-labelledby="recent-scans-heading">
      <div class="card-header">
        <div>
          <h2 id="recent-scans-heading" class="card-title">Recent Prescription Scans</h2>
          <p class="card-subtitle">Select any scan to inspect the original image, bounding boxes, and extracted medicines.</p>
        </div>
        <button type="button" class="btn btn--sm" id="scanner-refresh-list">Refresh</button>
      </div>
      <div id="scanner-history-list">
        <p class="card-subtitle">${state.backendOnline ? 'Loading scan history…' : 'Connect to local backend to view saved scans.'}</p>
      </div>
    </section>
  `;
}

export function bindPrescriptionScannerPage(root, store) {
  const listEl = root.querySelector('#scanner-history-list');

  const loadScans = async () => {
    if (!listEl) return;
    try {
      const scans = await apiClient.listPrescriptionScans(20);
      if (!Array.isArray(scans) || scans.length === 0) {
        listEl.innerHTML = `
          <div class="empty-state" style="padding:var(--space-4);">
            <p class="card-subtitle">No prescription scans yet. Click <strong>Upload Prescription</strong> above to scan your first prescription.</p>
          </div>`;
        return;
      }

      listEl.innerHTML = `
        <div style="display:flex;flex-direction:column;gap:var(--space-3);">
          ${scans.map((s) => {
            const conf = Math.round((s.overall_confidence || 0) * 100);
            const qual = Math.round(s.quality_score || 0);
            const isVerified = s.verification_status === 'verified';
            return `
              <article class="surface-card surface-card--subtle" style="padding:var(--space-3);display:flex;justify-content:space-between;align-items:center;gap:var(--space-3);flex-wrap:wrap;">
                <div>
                  <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
                    <strong>Scan ${escapeHtml((s.id || '').slice(0, 8))}</strong>
                    <span class="badge ${isVerified ? 'badge--clinician' : 'badge--warning'}">
                      ${isVerified ? 'Clinician Verified' : 'Pending Review'}
                    </span>
                    <span class="badge badge--extracted">Confidence: ${conf}%</span>
                    <span class="badge badge--evidence">Quality: ${qual}%</span>
                  </div>
                  <p class="card-subtitle" style="margin-block-start:4px;">
                    Created: ${escapeHtml(s.created_at || '—')}
                    ${s.doctor_name ? ` · Prescriber: ${escapeHtml(s.doctor_name)}` : ''}
                    ${s.prescription_date ? ` · Rx Date: ${escapeHtml(s.prescription_date)}` : ''}
                  </p>
                </div>
                <button type="button" class="btn btn--sm btn--primary" data-open-scan="${escapeHtml(s.id)}">
                  Review &amp; Edit
                </button>
              </article>`;
          }).join('')}
        </div>`;

      listEl.querySelectorAll('[data-open-scan]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const scanId = btn.getAttribute('data-open-scan');
          new PrescriptionScannerModal({
            scanId,
            onComplete: async () => {
              await store.refreshFromBackend?.();
              await loadScans();
              showToast('Prescription scan saved to Prescription Summary.');
            },
          });
        });
      });
    } catch (err) {
      listEl.innerHTML = `<p class="card-subtitle" style="color:var(--color-danger);">Unable to load scans: ${escapeHtml(err.message)}</p>`;
    }
  };

  root.querySelector('#scanner-page-upload-btn')?.addEventListener('click', () => {
    new PrescriptionScannerModal({
      onComplete: async () => {
        await store.refreshFromBackend?.();
        await loadScans();
        showToast('Prescription scan saved to Prescription Summary.');
      },
    });
  });

  root.querySelector('#scanner-page-camera-btn')?.addEventListener('click', () => {
    new PrescriptionScannerModal({
      openCamera: true,
      onComplete: async () => {
        await store.refreshFromBackend?.();
        await loadScans();
        showToast('Prescription scan saved to Prescription Summary.');
      },
    });
  });

  root.querySelector('#scanner-refresh-list')?.addEventListener('click', loadScans);
  loadScans();
}
