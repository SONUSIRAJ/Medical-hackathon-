import { escapeHtml, icon, showToast } from '../utils/dom.js';
import { formatBytes } from '../utils/format.js';
import { renderProvenanceBadge } from '../components/ProvenanceBadge.js';
import { closeModal, openModal } from '../components/Modal.js';
import { PrescriptionScannerModal } from '../components/PrescriptionScannerModal.js';
import { apiClient } from '../services/apiClient.js';

const ALLOWED_EXTENSIONS = ['.pdf', '.png', '.jpg', '.jpeg', '.webp'];
const MAX_BYTES = 15 * 1024 * 1024;

export function renderMedicalDocumentsPage(state) {
  const listHtml =
    state.documents.length === 0
      ? `
      <div class="empty-state">
        ${icon('documents', 'nav-link__icon')}
        <h2 class="card-title">No Medical Documents Uploaded</h2>
        <p class="card-subtitle">Upload a PDF lab report, prescription photo, or scan above to validate and preview.</p>
      </div>`
      : state.documents
          .map(
            (doc) => `
          <article class="surface-card surface-card--subtle" style="padding:var(--space-4);">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:var(--space-3);flex-wrap:wrap;">
              <div>
                <div style="display:flex;align-items:center;gap:var(--space-2);flex-wrap:wrap;">
                  <strong style="font-size:var(--text-base);">${escapeHtml(doc.name)}</strong>
                  <span class="badge badge--demo">${escapeHtml(doc.category)}</span>
                  ${renderProvenanceBadge(doc.provenance)}
                  <span class="badge ${doc.status === 'processed' ? 'badge--evidence' : 'badge--warning'}">
                    ${doc.status === 'processed' ? 'Extracted (Machine — Verify)' : 'Needs Retry / Manual Read'}
                  </span>
                </div>
                <p class="card-subtitle" style="margin-block-start:4px;">
                  Size: ${escapeHtml(formatBytes(doc.sizeBytes))} • Uploaded: ${escapeHtml(doc.uploadedAt)}
                  ${doc.ocr_engine ? ` • Engine: ${escapeHtml(doc.ocr_engine)}` : ''}
                </p>
              </div>
              <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;">
                <button type="button" class="btn btn--sm" data-doc-preview="${escapeHtml(doc.id)}">Preview &amp; Text</button>
                ${
                  doc.status === 'needs_retry'
                    ? `<button type="button" class="btn btn--teal btn--sm" data-doc-retry="${escapeHtml(doc.id)}">Retry Parse</button>`
                    : ''
                }
                <button type="button" class="btn btn--danger btn--sm" data-doc-remove="${escapeHtml(doc.id)}">Remove</button>
              </div>
            </div>
            <p style="font-size:var(--text-sm);margin-block-start:var(--space-2);">${escapeHtml(doc.summary)}</p>
            ${
              doc.missingNote
                ? `<p style="font-size:var(--text-xs);color:var(--color-warning);margin-block-start:4px;"><strong>Missing / Uncertainty:</strong> ${escapeHtml(doc.missingNote)}</p>`
                : ''
            }
          </article>`
          )
          .join('');

  return `
    <section class="surface-card">
      <div class="card-header">
        <div>
          <h1 class="card-title" style="font-size:var(--text-xl);">Medical Documents &amp; Extraction</h1>
          <p class="card-subtitle">
            Original uploaded files are preserved separately from machine-extracted text. Uploading a file does not imply clinical interpretation.
          </p>
        </div>
        <div class="field" style="min-inline-size:170px;">
          <label for="doc-category-select" class="sr-only">Document Category</label>
          <select id="doc-category-select" class="field__select">
            <option value="Lab Report">Lab Report</option>
            <option value="Prescription">Prescription</option>
            <option value="Scan Report">Scan Report</option>
            <option value="Clinical Photo">Clinical Photo</option>
          </select>
        </div>
      </div>

      <div id="doc-upload-error" class="safety-banner safety-banner--critical" hidden style="margin-block-end:var(--space-4);"></div>

      <div id="doc-dropzone" class="dropzone" tabindex="0" role="region" aria-label="Document upload dropzone">
        <div style="display:inline-flex;padding:12px;border-radius:50%;background:var(--color-tint-teal);color:var(--color-teal-700);margin-block-end:var(--space-2);">
          ${icon('upload', 'nav-link__icon')}
        </div>
        <h2 class="card-title">Drag &amp; drop medical files here</h2>
        <p class="card-subtitle" style="margin-block:6px var(--space-4);">Supports PDF, PNG, JPG, WEBP up to 15 MB (${state.backendOnline ? 'Uploads to Python API' : 'Local browser preview'})</p>
        <input id="doc-file-input" type="file" accept=".pdf,.png,.jpg,.jpeg,.webp" multiple hidden>
        <div style="display:flex;justify-content:center;gap:var(--space-2);flex-wrap:wrap;">
          <button type="button" class="btn btn--primary" id="doc-browse-btn">Choose Files</button>
          <button type="button" class="btn btn--teal" id="doc-scan-rx-btn">Scan Prescription (OCR)</button>
          <button type="button" class="btn" id="doc-add-sample-btn">+ Add Sample Lab Report</button>
        </div>
        <div id="doc-upload-progress" hidden style="max-inline-size:360px;margin:var(--space-4) auto 0;">
          <div style="display:flex;justify-content:space-between;font-size:var(--text-xs);margin-block-end:4px;">
            <span>Validating &amp; extracting...</span>
            <span id="doc-progress-pct">0%</span>
          </div>
          <div class="progress-track"><div class="progress-fill" id="doc-progress-fill" style="width:0%"></div></div>
        </div>
      </div>
    </section>

    <section class="surface-card" aria-labelledby="uploaded-docs-heading">
      <div class="card-header">
        <h2 id="uploaded-docs-heading" class="card-title">Uploaded Files (${state.documents.length})</h2>
        <span class="badge badge--demo">${state.backendOnline ? 'Python Storage Active' : 'Local Session Storage'}</span>
      </div>
      <div style="display:flex;flex-direction:column;gap:var(--space-3);">
        ${listHtml}
      </div>
    </section>
  `;
}

export function bindMedicalDocumentsPage(root, store) {
  const dropzone = root.querySelector('#doc-dropzone');
  const fileInput = root.querySelector('#doc-file-input');
  const browseBtn = root.querySelector('#doc-browse-btn');
  const sampleBtn = root.querySelector('#doc-add-sample-btn');
  const catSelect = root.querySelector('#doc-category-select');
  const scanRxBtn = root.querySelector('#doc-scan-rx-btn');
  scanRxBtn?.addEventListener('click', () => {
    new PrescriptionScannerModal({
      onComplete: async () => {
        await store.refreshFromBackend?.();
        showToast('Prescription scan saved for clinical review.');
      },
    });
  });
  const progressBox = root.querySelector('#doc-upload-progress');
  const progressFill = root.querySelector('#doc-progress-fill');
  const progressPct = root.querySelector('#doc-progress-pct');
  const errorBox = root.querySelector('#doc-upload-error');

  const showUploadError = (msg) => {
    if (!errorBox) return;
    errorBox.hidden = !msg;
    errorBox.textContent = msg ? `Upload Error: ${msg}` : '';
  };

  const ingestFiles = async (files) => {
    showUploadError('');
    const category = catSelect?.value || 'Lab Report';
    const list = Array.from(files || []);
    if (!list.length) return;

    for (const f of list) {
      const lower = f.name.toLowerCase();
      const validExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
      if (!validExt) {
        showUploadError(`Unsupported file "${f.name}". Allowed: PDF, PNG, JPG, WEBP.`);
        return;
      }
      if (f.size === 0 || f.size > MAX_BYTES) {
        showUploadError(`File "${f.name}" must be between 1 byte and 15 MB.`);
        return;
      }
    }

    progressBox.hidden = false;
    progressFill.style.width = '35%';
    progressPct.textContent = '35%';

    try {
      for (const f of list) {
        if (store.getState().backendOnline) {
          const res = await apiClient.uploadDocument(f, category);
          store.setLocalPreviewUrl(res.document.id, f);
          store.addDocument(res.document);
        } else {
          const docId = `doc-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
          store.setLocalPreviewUrl(docId, f);
          store.addDocument({
            id: docId,
            name: f.name,
            category,
            sizeBytes: f.size,
            uploadedAt: new Date().toISOString().slice(0, 10),
            status: 'processed',
            provenance: 'extracted',
            ocr_engine: 'offline-local-preview',
            extracted_text: '',
            summary: `Local file attached (${f.name}). Connect Python backend for PDF stream/OCR parsing.`,
            missingNote: 'Pending server-side parsing and clinician visual verification.',
            extractedFields: [{ key: 'MIME Type', value: f.type || 'Unknown', flag: 'Stored Locally' }]
          });
        }
      }
      progressFill.style.width = '100%';
      progressPct.textContent = '100%';
      showToast(`Uploaded ${list.length} file(s).`);
    } catch (err) {
      progressBox.hidden = true;
      showUploadError(err.message);
      showToast(`Upload failed: ${err.message}`);
    }
  };

  browseBtn?.addEventListener('click', () => fileInput?.click());
  fileInput?.addEventListener('change', (e) => ingestFiles(e.target.files));

  sampleBtn?.addEventListener('click', () => {
    store.addDocument({
      id: `doc-${Date.now()}`,
      name: `Iron_Studies_Sample_${new Date().toISOString().slice(11, 16).replace(':', '')}_DEMO.pdf`,
      category: catSelect?.value || 'Lab Report',
      sizeBytes: 312400,
      uploadedAt: new Date().toISOString().slice(0, 10),
      status: 'processed',
      provenance: 'extracted',
      ocr_engine: 'demo-sample',
      extracted_text: 'Synthetic Demo Extract: Ferritin 14 ng/mL | Serum Iron 48 mcg/dL',
      summary: 'Synthetic sample upload: Ferritin 14 ng/mL (below demo lab ref); Serum Iron 48 mcg/dL.',
      missingNote: 'Demo sample file — verify against physical lab printout.',
      extractedFields: [
        { key: 'Ferritin (Demo)', value: '14 ng/mL', flag: 'Attention' },
        { key: 'Serum Iron (Demo)', value: '48 mcg/dL', flag: 'Attention' }
      ]
    });
    showToast('Sample demo lab report added.');
  });

  if (dropzone) {
    ['dragenter', 'dragover'].forEach((evt) => {
      dropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        dropzone.classList.add('is-dragover');
      });
    });
    ['dragleave', 'drop'].forEach((evt) => {
      dropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        dropzone.classList.remove('is-dragover');
      });
    });
    dropzone.addEventListener('drop', (e) => {
      if (e.dataTransfer?.files?.length) ingestFiles(e.dataTransfer.files);
    });
  }

  root.querySelectorAll('[data-doc-preview]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const id = btn.getAttribute('data-doc-preview');
      const state = store.getState();
      const doc = state.documents.find((d) => d.id === id);
      if (!doc) return;
      const localPreview = store.getLocalPreview(id);
      const rows = (doc.extractedFields || [])
        .map(
          (f) => `<tr><td>${escapeHtml(f.key)}</td><td>${escapeHtml(f.value)}</td><td><span class="badge badge--demo">${escapeHtml(f.flag)}</span></td></tr>`
        )
        .join('');

      let mediaPreviewHtml = '<p class="card-subtitle">No local binary attached for this seeded demo entry.</p>';
      const previewUrl = localPreview?.url || (state.backendOnline && doc.storedPath ? `/api/documents/${encodeURIComponent(doc.id)}/file` : null);
      if (previewUrl) {
        if (doc.name.toLowerCase().endsWith('.pdf')) {
          mediaPreviewHtml = `<iframe src="${escapeHtml(previewUrl)}" title="Original PDF Preview" style="width:100%;height:260px;border:1px solid var(--color-border);border-radius:var(--radius-sm);"></iframe>`;
        } else {
          mediaPreviewHtml = `<img src="${escapeHtml(previewUrl)}" alt="${escapeHtml(doc.name)}" style="max-height:260px;margin-inline:auto;border-radius:var(--radius-sm);border:1px solid var(--color-border);">`;
        }
      }

      openModal({
        title: `Document Preview — ${doc.name}`,
        bodyHtml: `
          <div style="display:flex;gap:var(--space-2);margin-block-end:var(--space-3);flex-wrap:wrap;">
            <span class="badge badge--demo">${escapeHtml(doc.category)}</span>
            ${renderProvenanceBadge(doc.provenance)}
          </div>
          <div style="margin-block-end:var(--space-3);">${mediaPreviewHtml}</div>
          <p style="font-size:var(--text-sm);margin-block-end:var(--space-2);">${escapeHtml(doc.summary)}</p>
          ${
            doc.extracted_text
              ? `<details class="disclosure" style="margin-block-end:var(--space-3);">
                   <summary class="disclosure__trigger"><span>Machine-Extracted Text (Verify Manually)</span></summary>
                   <div class="disclosure__body"><pre style="white-space:pre-wrap;font-size:var(--text-xs);font-family:var(--font-mono);">${escapeHtml(doc.extracted_text)}</pre></div>
                 </details>`
              : ''
          }
          ${
            rows
              ? `<div class="data-table-wrap"><table class="data-table"><thead><tr><th>Field</th><th>Extracted Value</th><th>Flag</th></tr></thead><tbody>${rows}</tbody></table></div>`
              : ''
          }
          <p style="font-size:var(--text-xs);color:var(--color-warning);margin-block-start:var(--space-3);"><strong>Gap / Uncertainty:</strong> ${escapeHtml(doc.missingNote || 'None noted')}</p>
        `
      });
    });
  });

  root.querySelectorAll('[data-doc-retry]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const id = btn.getAttribute('data-doc-retry');
      try {
        if (store.getState().backendOnline) {
          const res = await apiClient.retryDocument(id);
          store.updateDocumentStatus(id, res.document);
        } else {
          store.updateDocumentStatus(id, {
            status: 'processed',
            summary: 'Marked ready for manual clinician visual verification.',
            missingNote: 'Verify scan directly with physical printout.'
          });
        }
        showToast('Document processing retried.');
      } catch (err) {
        showToast(err.message);
      }
    });
  });

  root.querySelectorAll('[data-doc-remove]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const id = btn.getAttribute('data-doc-remove');
      const doc = store.getState().documents.find((d) => d.id === id);
      openModal({
        title: 'Confirm Document Deletion',
        bodyHtml: `<p>Remove <strong>${escapeHtml(doc?.name || id)}</strong> from the workspace? This deletes the file record from the active session.</p>`,
        footerHtml: `
          <button type="button" class="btn" data-modal-close autofocus>Cancel</button>
          <button type="button" class="btn btn--danger" id="confirm-doc-delete">Delete Document</button>
        `
      });
      document.getElementById('confirm-doc-delete')?.addEventListener('click', async () => {
        try {
          if (store.getState().backendOnline) {
            await apiClient.deleteDocument(id);
          }
        } catch {
          // Local deletion continues if entry was only client-side
        }
        store.removeDocument(id);
        closeModal();
        showToast('Document deleted.');
      });
    });
  });
}
