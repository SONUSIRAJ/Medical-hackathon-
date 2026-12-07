/**
 * PrescriptionScannerModal.js
 * SUB ROSA ADITYA — Prescription Scanner & Medicine Intelligence
 *
 * Full-featured modal connected to `/api/prescriptions/*`:
 *  1. Landing view with Upload (drag-and-drop + file picker) and Camera capture
 *  2. Honest 7-stage processing status (never fakes backend completion)
 *  3. Split-screen Review & Verification:
 *       LEFT  — Zoomable prescription viewer (Original / Preprocessed) + OCR bounding boxes
 *       RIGHT — Editable structured medicine cards with Green/Amber/Red indicators,
 *               immutable raw OCR line, catalog match details, and clinician verify / patient save
 *  4. Supports opening an existing `scanId` directly in Review mode
 */

import { apiClient } from '../services/apiClient.js';
import { escapeHtml, showToast } from '../utils/dom.js';

const MAX_BYTES = 10 * 1024 * 1024; // Matches backend MAX_BYTES (10 MB)
const ALLOWED_MIME = new Set(['image/jpeg', 'image/png', 'image/webp', 'application/pdf']);
const ALLOWED_EXT = ['.jpg', '.jpeg', '.png', '.webp', '.pdf'];

const SCAN_STAGES = [
  'Uploading prescription to local server',
  'Checking image quality (blur, brightness, contrast, resolution)',
  'Correcting rotation and image alignment',
  'Recognizing text using local PaddleOCR',
  'Extracting medicine information using local AI',
  'Matching medicines against local catalog',
  'Calculating confidence and identifying uncertain fields',
];

export class PrescriptionScannerModal {
  constructor({ scanId = null, openCamera = false, onComplete = null } = {}) {
    this.onComplete = onComplete || (() => {});
    this._scanId = scanId;
    this._openCameraOnStart = Boolean(openCamera);
    this._scanResult = null;
    this._selectedItemId = null;
    this._editingItemId = null;
    this._zoom = 1;
    this._variant = 'preprocessed';
    this._showBoxes = true;
    this._cameraStream = null;
    this._previewObjectUrl = null;
    this._render();
  }

  _render() {
    this._overlay = document.createElement('div');
    this._overlay.id = 'rx-scanner-overlay';
    this._overlay.setAttribute('role', 'dialog');
    this._overlay.setAttribute('aria-modal', 'true');
    this._overlay.setAttribute('aria-label', 'Prescription Scanner');
    this._overlay.style.cssText = `
      position:fixed;inset:0;background:rgba(15,23,42,.58);
      display:flex;align-items:center;justify-content:center;
      z-index:9999;padding:12px;`;

    this._overlay.innerHTML = `
      <style>
        #rx-scanner-modal {
          background:#fff;border-radius:14px;width:100%;max-width:1060px;
          max-height:94vh;overflow:hidden;display:flex;flex-direction:column;
          box-shadow:0 20px 60px rgba(0,0,0,.28);border:1px solid #e2e8f0;
        }
        .rx-split-grid {
          display:grid;grid-template-columns:1fr 1.15fr;gap:16px;align-items:start;
        }
        @media (max-width: 768px) {
          .rx-split-grid { grid-template-columns:1fr; }
          #rx-scanner-modal { max-height:96vh;border-radius:10px; }
        }
        .rx-field-grid {
          display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px;
        }
        @media (max-width: 540px) {
          .rx-field-grid { grid-template-columns:1fr; }
        }
      </style>
      <div id="rx-scanner-modal">
        <div style="display:flex;align-items:center;justify-content:space-between;
                    padding:16px 22px;border-bottom:1px solid #e5e7eb;flex-shrink:0;">
          <div>
            <h2 style="margin:0;font-size:1.12rem;font-weight:700;color:#0f172a;">
              Prescription Scanner
            </h2>
            <p style="margin:3px 0 0;font-size:.8rem;color:#475569;">
              Local on-device OCR &amp; AI extraction · Never sent to cloud · Clinician verification required
            </p>
          </div>
          <button id="rx-close-btn" type="button" aria-label="Close scanner" style="
            border:1px solid #e2e8f0;background:#fff;cursor:pointer;
            font-size:1.1rem;color:#475569;padding:4px 10px;border-radius:8px;">✕</button>
        </div>

        <div id="rx-steps" style="
          display:flex;gap:0;padding:0 20px;border-bottom:1px solid #f1f5f9;
          flex-shrink:0;background:#f8fafc;overflow-x:auto;">
          ${['Upload / Capture', 'Local Processing', 'Review & Save'].map((s, i) => `
            <div class="rx-step" data-step="${i}" style="
              padding:10px 16px;font-size:.78rem;color:#94a3b8;
              border-bottom:2px solid transparent;white-space:nowrap;">
              <span class="rx-step-num" style="
                display:inline-flex;align-items:center;justify-content:center;
                width:18px;height:18px;border-radius:50%;background:#e2e8f0;
                font-size:.7rem;margin-right:6px;font-weight:600;">${i + 1}</span>${s}
            </div>`).join('')}
        </div>

        <div id="rx-body" style="flex:1;overflow-y:auto;padding:20px;"></div>

        <div id="rx-footer" style="
          padding:12px 22px;border-top:1px solid #e5e7eb;
          display:flex;justify-content:space-between;align-items:center;gap:10px;
          flex-wrap:wrap;flex-shrink:0;background:#f8fafc;">
          <div id="rx-footer-note" style="font-size:.78rem;color:#64748b;">
            Processed locally on your device.
          </div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;margin-left:auto;">
            <button id="rx-secondary-btn" type="button" class="btn">Cancel</button>
            <button id="rx-primary-btn" type="button" class="btn btn--primary">Start Scan</button>
          </div>
        </div>
      </div>`;

    document.body.appendChild(this._overlay);

    this._body = this._overlay.querySelector('#rx-body');
    this._primaryBtn = this._overlay.querySelector('#rx-primary-btn');
    this._secondaryBtn = this._overlay.querySelector('#rx-secondary-btn');
    this._footerNote = this._overlay.querySelector('#rx-footer-note');

    this._overlay.querySelector('#rx-close-btn').addEventListener('click', () => this.close());
    this._secondaryBtn.addEventListener('click', () => this._onSecondaryClick());
    this._primaryBtn.addEventListener('click', () => this._onPrimaryClick());

    if (this._scanId) {
      this._loadExistingScan(this._scanId);
    } else {
      this._goToStep(0);
      if (this._openCameraOnStart) {
        this._openCameraCapture();
      }
    }
  }

  _goToStep(step) {
    this._currentStep = step;
    this._updateStepIndicator(step);
    if (step === 0) this._renderUploadStep();
    else if (step === 1) this._renderScanningStep();
    else if (step === 2) this._renderReviewStep();
  }

  _updateStepIndicator(active) {
    this._overlay.querySelectorAll('.rx-step').forEach((el, i) => {
      const num = el.querySelector('.rx-step-num');
      if (i < active) {
        el.style.color = '#059669';
        el.style.borderBottomColor = '#059669';
        num.style.background = '#059669';
        num.style.color = '#fff';
        num.textContent = '✓';
      } else if (i === active) {
        el.style.color = '#2563eb';
        el.style.borderBottomColor = '#2563eb';
        num.style.background = '#2563eb';
        num.style.color = '#fff';
        num.textContent = String(i + 1);
      } else {
        el.style.color = '#94a3b8';
        el.style.borderBottomColor = 'transparent';
        num.style.background = '#e2e8f0';
        num.style.color = '#64748b';
        num.textContent = String(i + 1);
      }
    });
  }

  // ── Step 0: Landing / Upload / Camera ──────────────────────────────────── //
  _renderUploadStep() {
    this._stopCameraStream();
    this._selectedFile = null;
    const cameraSupported = Boolean(navigator.mediaDevices?.getUserMedia);

    this._body.innerHTML = `
      <div style="margin-bottom:14px;padding:12px 14px;background:#f0fdf4;border:1px solid #bbf7d0;
                  border-radius:10px;font-size:.82rem;color:#166534;">
        <strong>Local Privacy Guarantee:</strong> Your prescription image is processed locally using
        OpenCV, PaddleOCR, and local AI on this machine. It is never uploaded to cloud AI providers.
      </div>

      <div id="rx-upload-error" class="safety-banner safety-banner--critical" hidden style="margin-bottom:12px;"></div>

      <div id="rx-dropzone" style="
        border:2px dashed #cbd5e1;border-radius:12px;padding:34px 20px;
        text-align:center;cursor:pointer;transition:border-color .2s;background:#f8fafc;">
        <p style="margin:0 0 6px;font-weight:700;color:#0f172a;font-size:1rem;">
          Upload or Capture Prescription
        </p>
        <p style="margin:0 0 14px;color:#475569;font-size:.84rem;">
          Drag &amp; drop a prescription image or PDF here, or choose an option below.
        </p>
        <input type="file" id="rx-file-input" accept=".jpg,.jpeg,.png,.webp,.pdf,image/jpeg,image/png,image/webp,application/pdf" style="display:none;">
        <input type="file" id="rx-camera-file-input" accept="image/*" capture="environment" style="display:none;">
        <div style="display:flex;justify-content:center;gap:10px;flex-wrap:wrap;">
          <button type="button" class="btn btn--primary" id="rx-browse-btn">Upload Prescription</button>
          <button type="button" class="btn btn--teal" id="rx-camera-btn">
            ${cameraSupported ? 'Take Photo (Camera)' : 'Capture Photo'}
          </button>
        </div>
        <p style="margin:14px 0 0;color:#64748b;font-size:.76rem;">
          Supported formats: <strong>JPG, PNG, WEBP, PDF</strong> · Maximum file size: <strong>10 MB</strong>
        </p>
      </div>

      <div id="rx-camera-box" hidden style="margin-top:14px;border:1px solid #cbd5e1;border-radius:10px;padding:12px;background:#0f172a;text-align:center;">
        <video id="rx-camera-video" autoplay playsinline style="width:100%;max-height:320px;border-radius:8px;background:#000;"></video>
        <div style="display:flex;justify-content:center;gap:10px;margin-top:10px;">
          <button type="button" class="btn btn--teal" id="rx-capture-snap-btn">Capture Photograph</button>
          <button type="button" class="btn" id="rx-capture-cancel-btn">Close Camera</button>
        </div>
      </div>

      <div id="rx-preview-area" style="display:none;margin-top:14px;"></div>

      <div style="margin-top:14px;padding:12px 14px;background:#fffbeb;
                  border-radius:8px;border:1px solid #fcd34d;font-size:.8rem;color:#78350f;">
        <strong>Medical Safety Notice:</strong> OCR extraction and medicine catalog matching are assistive only
        and do not constitute clinical verification. Patients cannot approve their own prescriptions.
      </div>`;

    const dropzone = this._body.querySelector('#rx-dropzone');
    const fileInput = this._body.querySelector('#rx-file-input');
    const cameraInput = this._body.querySelector('#rx-camera-file-input');
    const browseBtn = this._body.querySelector('#rx-browse-btn');
    const cameraBtn = this._body.querySelector('#rx-camera-btn');

    browseBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      fileInput.click();
    });
    cameraBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      if (cameraSupported) {
        this._openCameraCapture();
      } else {
        cameraInput.click();
      }
    });
    dropzone.addEventListener('click', () => fileInput.click());
    dropzone.addEventListener('dragover', (e) => {
      e.preventDefault();
      dropzone.style.borderColor = '#2563eb';
      dropzone.style.background = '#eff6ff';
    });
    dropzone.addEventListener('dragleave', () => {
      dropzone.style.borderColor = '#cbd5e1';
      dropzone.style.background = '#f8fafc';
    });
    dropzone.addEventListener('drop', (e) => {
      e.preventDefault();
      dropzone.style.borderColor = '#cbd5e1';
      dropzone.style.background = '#f8fafc';
      this._handleFile(e.dataTransfer.files[0]);
    });
    fileInput.addEventListener('change', () => this._handleFile(fileInput.files[0]));
    cameraInput.addEventListener('change', () => this._handleFile(cameraInput.files[0]));

    this._primaryBtn.textContent = 'Start Scanning';
    this._primaryBtn.disabled = true;
    this._primaryBtn.style.opacity = '0.5';
    this._secondaryBtn.textContent = 'Cancel';
    this._footerNote.textContent = 'Select a prescription image or PDF to begin.';
  }

  async _openCameraCapture() {
    const box = this._body.querySelector('#rx-camera-box');
    const video = this._body.querySelector('#rx-camera-video');
    const snapBtn = this._body.querySelector('#rx-capture-snap-btn');
    const cancelBtn = this._body.querySelector('#rx-capture-cancel-btn');
    const cameraInput = this._body.querySelector('#rx-camera-file-input');
    if (!box || !video) return;

    try {
      this._stopCameraStream();
      this._cameraStream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' },
        audio: false,
      });
      video.srcObject = this._cameraStream;
      box.hidden = false;

      snapBtn.onclick = () => {
        const canvas = document.createElement('canvas');
        canvas.width = video.videoWidth || 1280;
        canvas.height = video.videoHeight || 720;
        canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
        canvas.toBlob((blob) => {
          if (blob) {
            const file = new File([blob], `rx_camera_${Date.now()}.jpg`, { type: 'image/jpeg' });
            this._handleFile(file);
          }
          this._stopCameraStream();
          box.hidden = true;
        }, 'image/jpeg', 0.92);
      };

      cancelBtn.onclick = () => {
        this._stopCameraStream();
        box.hidden = true;
      };
    } catch {
      // Fallback to native mobile camera file input if webcam permission/device unavailable
      cameraInput?.click();
    }
  }

  _stopCameraStream() {
    if (this._cameraStream) {
      this._cameraStream.getTracks().forEach((t) => t.stop());
      this._cameraStream = null;
    }
  }

  _showUploadError(msg) {
    const errBox = this._body.querySelector('#rx-upload-error');
    if (!errBox) return;
    errBox.hidden = !msg;
    errBox.textContent = msg || '';
  }

  _handleFile(file) {
    if (!file) return;
    this._showUploadError('');

    const lower = (file.name || '').toLowerCase();
    const validExt = ALLOWED_EXT.some((ext) => lower.endsWith(ext));
    const validMime = !file.type || ALLOWED_MIME.has(file.type);
    if (!validExt || !validMime) {
      this._showUploadError(`Unsupported file "${file.name}". Allowed formats: JPG, PNG, WEBP, PDF.`);
      return;
    }
    if (file.size === 0) {
      this._showUploadError('Selected file is empty (0 bytes).');
      return;
    }
    if (file.size > MAX_BYTES) {
      this._showUploadError(`File "${file.name}" exceeds the 10 MB maximum limit.`);
      return;
    }

    this._selectedFile = file;
    const preview = this._body.querySelector('#rx-preview-area');
    preview.style.display = 'block';

    if (this._previewObjectUrl) {
      URL.revokeObjectURL(this._previewObjectUrl);
      this._previewObjectUrl = null;
    }

    if (file.type.startsWith('image/')) {
      this._previewObjectUrl = URL.createObjectURL(file);
      preview.innerHTML = `
        <div style="display:flex;align-items:center;gap:14px;padding:12px 14px;
                    background:#f8fafc;border-radius:10px;border:1px solid #cbd5e1;flex-wrap:wrap;">
          <img src="${this._previewObjectUrl}" alt="Selected prescription preview"
               style="width:96px;height:96px;object-fit:contain;border-radius:6px;background:#fff;border:1px solid #e2e8f0;">
          <div style="flex:1;min-width:160px;">
            <p style="margin:0;font-weight:600;color:#0f172a;font-size:.9rem;">${escapeHtml(file.name)}</p>
            <p style="margin:4px 0 0;color:#475569;font-size:.8rem;">
              ${(file.size / 1024).toFixed(0)} KB · ${escapeHtml(file.type || 'image')}
            </p>
          </div>
          <div style="display:flex;gap:8px;">
            <button type="button" id="rx-replace-file" class="btn btn--sm">Replace</button>
            <button type="button" id="rx-remove-file" class="btn btn--danger btn--sm">Remove</button>
          </div>
        </div>`;
    } else {
      preview.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;
                    padding:12px 14px;background:#f8fafc;border-radius:10px;border:1px solid #cbd5e1;">
          <span style="color:#0f172a;font-size:.88rem;">PDF: ${escapeHtml(file.name)} (${(file.size / 1024).toFixed(0)} KB)</span>
          <div style="display:flex;gap:8px;">
            <button type="button" id="rx-replace-file" class="btn btn--sm">Replace</button>
            <button type="button" id="rx-remove-file" class="btn btn--danger btn--sm">Remove</button>
          </div>
        </div>`;
    }

    preview.querySelector('#rx-remove-file')?.addEventListener('click', () => {
      this._selectedFile = null;
      preview.style.display = 'none';
      preview.innerHTML = '';
      this._primaryBtn.disabled = true;
      this._primaryBtn.style.opacity = '0.5';
    });
    preview.querySelector('#rx-replace-file')?.addEventListener('click', () => {
      this._body.querySelector('#rx-file-input')?.click();
    });

    this._primaryBtn.disabled = false;
    this._primaryBtn.style.opacity = '1';
    this._footerNote.textContent = 'Ready to scan locally.';
  }

  // ── Step 1: Honest Scanning Progress ───────────────────────────────────── //
  _renderScanningStep() {
    this._stopCameraStream();
    this._body.innerHTML = `
      <div style="max-width:600px;margin:12px auto;">
        <h3 style="margin:0 0 6px;color:#0f172a;font-size:1.05rem;">
          Processing Prescription Locally…
        </h3>
        <p style="margin:0 0 16px;color:#475569;font-size:.84rem;">
          Running real quality checks, PaddleOCR, and local AI extraction. Stages are confirmed only when the backend completes.
        </p>
        <ol id="rx-stage-list" style="list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:8px;">
          ${SCAN_STAGES.map((label, idx) => `
            <li data-stage="${idx}" style="
              display:flex;align-items:center;gap:10px;padding:10px 12px;
              border-radius:8px;border:1px solid #e2e8f0;background:${idx === 0 ? '#eff6ff' : '#f8fafc'};
              font-size:.84rem;color:${idx === 0 ? '#1d4ed8' : '#64748b'};">
              <span class="rx-stage-icon" style="font-weight:700;">${idx === 0 ? '⏳' : '○'}</span>
              <span>${idx + 1}. ${escapeHtml(label)}</span>
            </li>`).join('')}
        </ol>
      </div>`;

    this._primaryBtn.disabled = true;
    this._primaryBtn.style.opacity = '0.5';
    this._primaryBtn.textContent = 'Scanning…';
    this._secondaryBtn.textContent = 'Close';
    this._footerNote.textContent = 'Waiting for local backend pipeline response…';

    this._uploadAndScan();
  }

  async _uploadAndScan() {
    const formData = new FormData();
    formData.append('file', this._selectedFile);

    // Mark upload stage active, remaining stages waiting on backend
    const stage0 = this._body.querySelector('[data-stage="0"]');
    if (stage0) {
      stage0.querySelector('.rx-stage-icon').textContent = '✓';
      stage0.style.background = '#f0fdf4';
      stage0.style.color = '#166534';
    }
    const stage1 = this._body.querySelector('[data-stage="1"]');
    if (stage1) {
      stage1.querySelector('.rx-stage-icon').textContent = '⏳';
      stage1.style.background = '#eff6ff';
      stage1.style.color = '#1d4ed8';
    }

    try {
      const resp = await fetch('/api/prescriptions/scan', {
        method: 'POST',
        headers: apiClient.headers(),
        body: formData,
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${resp.status}`);
      }
      this._scanResult = await resp.json();
      this._goToStep(2);
    } catch (err) {
      this._renderError(err.message);
    }
  }

  async _loadExistingScan(scanId) {
    this._body.innerHTML = `<p style="padding:24px;text-align:center;color:#475569;">Loading scan ${escapeHtml(scanId)}…</p>`;
    try {
      const data = await apiClient.getPrescriptionScan(scanId);
      const scan = data.scan || {};
      this._scanResult = {
        scan_id: scan.id,
        patient_id: scan.patient_id,
        quality: {
          final_score: scan.quality_score,
          ...(typeof scan.quality_metrics_json === 'object' ? scan.quality_metrics_json : {}),
        },
        ocr_lines: Array.isArray(scan.ocr_lines_json) ? scan.ocr_lines_json : [],
        extracted: {
          doctor_name: scan.doctor_name,
          doctor_registration: scan.doctor_registration_no,
          clinic_name: scan.clinic_name,
          prescription_date: scan.prescription_date,
        },
        items: data.items || [],
        overall_confidence: scan.overall_confidence || 0,
        verification_status: scan.verification_status || 'pending_review',
        errors: [],
      };
      this._goToStep(2);
    } catch (err) {
      this._renderError(err.message || 'Unable to load prescription scan.');
    }
  }

  _renderError(msg) {
    this._body.innerHTML = `
      <div style="text-align:center;padding:32px;">
        <h3 style="margin:0 0 8px;color:#dc2626;">Scan Failed</h3>
        <p style="color:#475569;font-size:.88rem;">${escapeHtml(msg)}</p>
      </div>`;
    this._primaryBtn.disabled = false;
    this._primaryBtn.textContent = 'Try Again';
    this._primaryBtn.style.opacity = '1';
    this._currentStep = -1;
    this._footerNote.textContent = 'Scan could not be completed.';
  }

  // ── Step 2: Review & Verification ──────────────────────────────────────── //
  _renderReviewStep() {
    const r = this._scanResult;
    if (!r || r.status === 'rejected_quality') {
      this._body.innerHTML = `
        <div style="text-align:center;padding:32px;max-width:520px;margin:0 auto;">
          <h3 style="margin:0 0 8px;color:#b45309;">Image Quality Too Low</h3>
          <p style="color:#475569;font-size:.88rem;">
            ${escapeHtml(r?.guidance || 'Please retake or upload a clearer, brighter prescription image.')}
          </p>
        </div>`;
      this._primaryBtn.textContent = 'Upload New Image';
      this._primaryBtn.disabled = false;
      this._primaryBtn.style.opacity = '1';
      this._currentStep = -1;
      this._footerNote.textContent = 'Quality gate rejected image.';
      return;
    }

    const items = r.items || [];
    const overall = Math.round((r.overall_confidence || 0) * 100);
    const confColour = overall >= 85 ? '#059669' : overall >= 60 ? '#d97706' : '#dc2626';
    const isClinician = apiClient.role === 'clinician';
    const hasUncertain = items.some((it) => {
      const c = Number(it.confidence_score || 0);
      const flags = Array.isArray(it.safety_flags_json) ? it.safety_flags_json : [];
      return c < 0.60 || flags.includes('UNVERIFIED_NAME') || flags.includes('REQUIRES_CLINICIAN_VERIFICATION');
    });

    this._body.innerHTML = `
      <div style="display:flex;gap:10px;margin-bottom:12px;flex-wrap:wrap;align-items:center;">
        ${this._pillBadge('Quality', r.quality?.final_score != null ? Math.round(r.quality.final_score) + '%' : 'N/A', '#2563eb')}
        ${this._pillBadge('Confidence', overall + '%', confColour)}
        ${this._pillBadge('Medicines', items.length, '#0d9488')}
        ${this._pillBadge('Status', (r.verification_status || 'pending_review').replace(/_/g, ' '), r.verification_status === 'verified' ? '#059669' : '#d97706')}
      </div>

      ${r.errors?.length ? `
        <div class="safety-banner safety-banner--critical" style="margin-bottom:12px;">
          ${escapeHtml(r.errors.join(' · '))}
        </div>` : ''}

      ${r.extracted?.doctor_name || r.extracted?.prescription_date ? `
        <div style="margin-bottom:12px;padding:10px 14px;background:#f0fdf4;border-radius:8px;border:1px solid #bbf7d0;font-size:.84rem;color:#14532d;">
          <strong>Prescriber:</strong> ${escapeHtml(r.extracted.doctor_name || 'Not detected')}
          ${r.extracted.prescription_date ? ` · <strong>Date:</strong> ${escapeHtml(r.extracted.prescription_date)}` : ''}
        </div>` : ''}

      <div class="rx-split-grid">
        <!-- LEFT: Zoomable Prescription Viewer -->
        <div style="border:1px solid #cbd5e1;border-radius:10px;overflow:hidden;background:#0f172a;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;
                      padding:8px 10px;background:#1e293b;color:#f8fafc;flex-wrap:wrap;">
            <div style="display:flex;gap:4px;align-items:center;">
              <button type="button" id="rx-var-prep" class="btn btn--sm" style="padding:3px 8px;font-size:.74rem;">OCR View</button>
              <button type="button" id="rx-var-orig" class="btn btn--sm" style="padding:3px 8px;font-size:.74rem;">Original</button>
              <label style="font-size:.74rem;display:flex;align-items:center;gap:4px;margin-left:4px;cursor:pointer;">
                <input type="checkbox" id="rx-toggle-boxes" ${this._showBoxes ? 'checked' : ''}> Boxes
              </label>
            </div>
            <div style="display:flex;gap:4px;align-items:center;">
              <button type="button" id="rx-zoom-out" class="btn btn--sm" style="padding:3px 8px;font-size:.74rem;">−</button>
              <span id="rx-zoom-label" style="font-size:.74rem;min-width:40px;text-align:center;">${Math.round(this._zoom * 100)}%</span>
              <button type="button" id="rx-zoom-in" class="btn btn--sm" style="padding:3px 8px;font-size:.74rem;">+</button>
              <button type="button" id="rx-zoom-reset" class="btn btn--sm" style="padding:3px 8px;font-size:.74rem;">Reset</button>
            </div>
          </div>
          <div id="rx-canvas-scroll" style="overflow:auto;max-height:430px;padding:8px;text-align:center;">
            <canvas id="rx-image-canvas" style="transform-origin:top left;display:inline-block;"></canvas>
            <p id="rx-image-placeholder" style="color:#94a3b8;font-size:.8rem;padding:24px 0;display:none;">
              Image preview unavailable
            </p>
          </div>
        </div>

        <!-- RIGHT: Extracted Medicines & Inline Editor -->
        <div id="rx-items-col" style="display:flex;flex-direction:column;gap:10px;max-height:480px;overflow-y:auto;">
          ${items.length === 0
            ? `<div class="surface-card surface-card--subtle" style="padding:16px;">
                 <p style="margin:0;color:#475569;font-size:.86rem;">
                   No structured medicine items were extracted. Check the raw OCR text below or upload a clearer image.
                 </p>
               </div>`
            : items.map((item, i) => this._renderMedicineCard(item, i)).join('')}
        </div>
      </div>

      <details style="margin-top:14px;">
        <summary style="cursor:pointer;font-size:.82rem;color:#475569;user-select:none;">
          Show Raw OCR Text (Doctor's Written Text — Immutable)
        </summary>
        <pre style="margin:8px 0 0;padding:12px;background:#f8fafc;border-radius:8px;
                    font-size:.76rem;white-space:pre-wrap;color:#1e293b;border:1px solid #cbd5e1;">${escapeHtml(
                      (r.ocr_lines || []).map((l) => `[${l.line_id}] (${Math.round((l.confidence || 0) * 100)}%) ${l.text}`).join('\n') || 'No OCR lines'
                    )}</pre>
      </details>

      ${hasUncertain ? `
        <div style="margin-top:12px;padding:12px 14px;background:#fef3c7;border-radius:8px;
                    border:1px solid #fcd34d;font-size:.82rem;color:#78350f;">
          <label style="display:flex;align-items:flex-start;gap:8px;cursor:pointer;">
            <input type="checkbox" id="rx-confirm-uncertain" style="margin-top:3px;">
            <span><strong>Review Required:</strong> Some items have low confidence or unverified names (amber/red).
              I have reviewed the original prescription image and confirm saving these items for clinical review.</span>
          </label>
        </div>` : ''}

      <div style="margin-top:10px;padding:10px 14px;background:#f8fafc;border-radius:8px;
                  border:1px solid #e2e8f0;font-size:.78rem;color:#475569;">
        <strong>Verification Policy:</strong> OCR extraction and catalog matching are not clinical verification.
        ${isClinician
          ? 'As a clinician, approving this scan marks the saved prescriptions as Clinician Confirmed.'
          : 'Saving adds these items to your Prescription Summary as "Needs Verification" until a clinician confirms them.'}
      </div>`;

    this._loadImageOnCanvas(r.scan_id, items, r.ocr_lines || []);
    this._bindReviewEvents(items, hasUncertain);

    this._primaryBtn.textContent = isClinician
      ? 'Verify & Approve Prescription'
      : 'Save for Clinician Review';
    this._primaryBtn.disabled = items.length === 0;
    this._primaryBtn.style.opacity = items.length === 0 ? '0.5' : '1';
    this._secondaryBtn.textContent = 'Close';
    this._footerNote.textContent = isClinician
      ? 'Clinician mode: approving verifies items and records audit log.'
      : 'Patient mode: saving creates unverified entries for clinician review.';
  }

  _renderMedicineCard(item) {
    const conf = Math.round((item.confidence_score || 0) * 100);
    const flags = Array.isArray(item.safety_flags_json) ? item.safety_flags_json : [];
    const level = conf >= 85 && !flags.includes('UNVERIFIED_NAME') ? 'high' : conf >= 60 ? 'medium' : 'low';
    const borderColour = { high: '#10b981', medium: '#f59e0b', low: '#ef4444' }[level];
    const badgeColour = { high: '#d1fae5', medium: '#fef3c7', low: '#fee2e2' }[level];
    const textColour = { high: '#065f46', medium: '#78350f', low: '#7f1d1d' }[level];
    const isEditing = this._editingItemId === item.id;
    const isClinician = apiClient.role === 'clinician';
    const isVerified = item.verification_status === 'verified';

    const matchLabel = item.catalog_match_status === 'exact_catalog_match'
      ? 'Catalog: Exact Match'
      : item.catalog_match_status === 'fuzzy_catalog_match'
      ? 'Catalog: Fuzzy Match (Review)'
      : 'Catalog: Unverified Name';

    return `
      <div class="rx-med-card" data-item-id="${escapeHtml(item.id)}" style="
        border:2px solid ${borderColour};border-radius:10px;padding:12px 14px;background:#fff;">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap;">
          <div>
            <p style="margin:0;font-weight:700;font-size:.94rem;color:#0f172a;">
              ${escapeHtml(item.generic_name || item.brand_name || item.ocr_raw_line || 'Unidentified')}
            </p>
            ${item.brand_name ? `<p style="margin:2px 0 0;font-size:.77rem;color:#475569;">Brand: ${escapeHtml(item.brand_name)}</p>` : ''}
          </div>
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
            <span style="font-size:.72rem;padding:2px 8px;border-radius:10px;background:${badgeColour};color:${textColour};font-weight:600;">
              ${conf}% ${level.toUpperCase()}
            </span>
            <span style="font-size:.72rem;padding:2px 8px;border-radius:10px;background:${isVerified ? '#d1fae5' : '#fef3c7'};color:${isVerified ? '#065f46' : '#78350f'};">
              ${isVerified ? 'Verified' : 'Needs Review'}
            </span>
          </div>
        </div>

        <p style="margin:6px 0;font-size:.76rem;color:#475569;">
          <strong>Doctor's OCR Text (Immutable):</strong> <code>${escapeHtml(item.ocr_raw_line || '—')}</code>
          · <span>${escapeHtml(matchLabel)}</span>
        </p>

        <div style="display:flex;flex-wrap:wrap;gap:6px;margin:6px 0;font-size:.76rem;">
          ${this._tag(`Strength: ${item.strength || 'Unclear'}`, '#eff6ff', '#1d4ed8')}
          ${this._tag(`Form: ${item.formulation || '—'}`, '#f0fdf4', '#065f46')}
          ${this._tag(`Dose: ${item.prescribed_dose || '—'}`, '#f8fafc', '#334155')}
          ${this._tag(`Freq: ${item.frequency_normalized || item.frequency_raw || 'Unclear'}`, '#faf5ff', '#6b21a8')}
          ${this._tag(`Timing: ${item.timing || '—'}`, '#f8fafc', '#334155')}
          ${this._tag(`Duration: ${item.duration || '—'}`, '#f8fafc', '#334155')}
        </div>

        ${item.special_instructions ? `
          <p style="margin:4px 0 0;font-size:.78rem;color:#334155;font-style:italic;">
            Instructions: "${escapeHtml(item.special_instructions)}"
          </p>` : ''}

        ${flags.length ? `
          <p style="margin:6px 0 0;font-size:.74rem;color:#b91c1c;">
            <strong>Flags:</strong> ${escapeHtml(flags.join(', '))}
          </p>` : ''}

        <div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;">
          <button type="button" class="btn btn--sm rx-edit-btn" data-edit-id="${escapeHtml(item.id)}">
            ${isEditing ? 'Cancel Edit' : 'Edit Fields'}
          </button>
          ${isClinician && !isVerified ? `
            <button type="button" class="btn btn--teal btn--sm rx-verify-item-btn" data-verify-id="${escapeHtml(item.id)}">
              Verify Item
            </button>` : ''}
        </div>

        ${isEditing ? `
          <form class="rx-item-edit-form" data-form-item-id="${escapeHtml(item.id)}" style="
            margin-top:10px;padding-top:10px;border-top:1px solid #e2e8f0;">
            <div class="rx-field-grid">
              <label style="font-size:.75rem;">Generic Name
                <input class="field__input" name="generic_name" value="${escapeHtml(item.generic_name || '')}">
              </label>
              <label style="font-size:.75rem;">Strength
                <input class="field__input" name="strength" value="${escapeHtml(item.strength || '')}">
              </label>
              <label style="font-size:.75rem;">Formulation
                <input class="field__input" name="formulation" value="${escapeHtml(item.formulation || '')}">
              </label>
              <label style="font-size:.75rem;">Dosage
                <input class="field__input" name="prescribed_dose" value="${escapeHtml(item.prescribed_dose || '')}">
              </label>
              <label style="font-size:.75rem;">Frequency
                <input class="field__input" name="frequency_raw" value="${escapeHtml(item.frequency_raw || item.frequency_normalized || '')}">
              </label>
              <label style="font-size:.75rem;">Timing
                <input class="field__input" name="timing" value="${escapeHtml(item.timing || '')}">
              </label>
              <label style="font-size:.75rem;">Duration
                <input class="field__input" name="duration" value="${escapeHtml(item.duration || '')}">
              </label>
              <label style="font-size:.75rem;">Instructions
                <input class="field__input" name="special_instructions" value="${escapeHtml(item.special_instructions || '')}">
              </label>
            </div>
            <div style="margin-top:8px;display:flex;justify-content:flex-end;">
              <button type="submit" class="btn btn--primary btn--sm">Save Corrections</button>
            </div>
          </form>` : ''}
      </div>`;
  }

  _bindReviewEvents(items, hasUncertain) {
    const r = this._scanResult;

    this._body.querySelector('#rx-zoom-in')?.addEventListener('click', () => {
      this._zoom = Math.min(3, +(this._zoom + 0.25).toFixed(2));
      this._applyZoom();
    });
    this._body.querySelector('#rx-zoom-out')?.addEventListener('click', () => {
      this._zoom = Math.max(0.5, +(this._zoom - 0.25).toFixed(2));
      this._applyZoom();
    });
    this._body.querySelector('#rx-zoom-reset')?.addEventListener('click', () => {
      this._zoom = 1;
      this._applyZoom();
    });

    this._body.querySelector('#rx-var-prep')?.addEventListener('click', () => {
      this._variant = 'preprocessed';
      this._loadImageOnCanvas(r.scan_id, items, r.ocr_lines || []);
    });
    this._body.querySelector('#rx-var-orig')?.addEventListener('click', () => {
      this._variant = 'original';
      this._loadImageOnCanvas(r.scan_id, items, r.ocr_lines || []);
    });
    this._body.querySelector('#rx-toggle-boxes')?.addEventListener('change', (e) => {
      this._showBoxes = e.target.checked;
      this._loadImageOnCanvas(r.scan_id, items, r.ocr_lines || []);
    });

    this._body.querySelectorAll('.rx-edit-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = btn.dataset.editId;
        this._editingItemId = this._editingItemId === id ? null : id;
        this._renderReviewStep();
      });
    });

    this._body.querySelectorAll('.rx-verify-item-btn').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const id = btn.dataset.verifyId;
        try {
          await apiClient.verifyPrescriptionItem(r.scan_id, id, { notes: 'Verified via scanner UI' });
          const target = items.find((i) => i.id === id);
          if (target) target.verification_status = 'verified';
          showToast('Medicine item verified.');
          this._renderReviewStep();
        } catch (err) {
          showToast(err.message || 'Verification failed.');
        }
      });
    });

    this._body.querySelectorAll('.rx-item-edit-form').forEach((form) => {
      form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const itemId = form.dataset.formItemId;
        const item = items.find((i) => i.id === itemId);
        if (!item) return;

        const fd = new FormData(form);
        const editableFields = [
          'generic_name', 'strength', 'formulation', 'prescribed_dose',
          'frequency_raw', 'timing', 'duration', 'special_instructions',
        ];
        try {
          for (const field of editableFields) {
            const newVal = String(fd.get(field) ?? '').trim();
            const oldVal = String(item[field] ?? '').trim();
            if (newVal !== oldVal) {
              await apiClient.correctPrescriptionItem(r.scan_id, itemId, {
                field_name: field,
                new_value: newVal,
                reason: 'Reviewed in Prescription Scanner UI',
              });
              item[field] = newVal;
              if (field === 'frequency_raw') item.frequency_normalized = newVal;
            }
          }
          this._editingItemId = null;
          showToast('Corrections saved to audit log.');
          this._renderReviewStep();
        } catch (err) {
          showToast(err.message || 'Failed to save corrections.');
        }
      });
    });

    this._hasUncertainItems = hasUncertain;
  }

  _applyZoom() {
    const canvas = this._body.querySelector('#rx-image-canvas');
    const label = this._body.querySelector('#rx-zoom-label');
    if (canvas) {
      canvas.style.transform = `scale(${this._zoom})`;
    }
    if (label) {
      label.textContent = `${Math.round(this._zoom * 100)}%`;
    }
  }

  _loadImageOnCanvas(scanId, items, ocrLines) {
    const canvas = this._body.querySelector('#rx-image-canvas');
    const placeholder = this._body.querySelector('#rx-image-placeholder');
    if (!canvas) return;

    fetch(`/api/prescriptions/scans/${encodeURIComponent(scanId)}/image?variant=${this._variant}`, {
      headers: apiClient.headers(),
    })
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.blob();
      })
      .then((blob) => {
        const objUrl = URL.createObjectURL(blob);
        const img = new Image();
        img.onload = () => {
          canvas.style.display = 'inline-block';
          if (placeholder) placeholder.style.display = 'none';
          canvas.width = img.naturalWidth;
          canvas.height = img.naturalHeight;
          const maxDispW = 440;
          if (img.naturalWidth > maxDispW) {
            canvas.style.width = `${maxDispW}px`;
            canvas.style.height = 'auto';
          }
          const ctx = canvas.getContext('2d');
          ctx.drawImage(img, 0, 0);

          if (this._showBoxes && this._variant === 'preprocessed') {
            (ocrLines || []).forEach((line) => {
              const bbox = line.bbox;
              if (!Array.isArray(bbox) || bbox.length < 4) return;
              const conf = Number(line.confidence || 0);
              ctx.strokeStyle = conf >= 0.85 ? '#10b981' : conf >= 0.60 ? '#f59e0b' : '#ef4444';
              ctx.lineWidth = 2;
              ctx.beginPath();
              ctx.moveTo(bbox[0][0], bbox[0][1]);
              bbox.slice(1).forEach((pt) => ctx.lineTo(pt[0], pt[1]));
              ctx.closePath();
              ctx.stroke();
            });
          }
          this._applyZoom();
          URL.revokeObjectURL(objUrl);
        };
        img.src = objUrl;
      })
      .catch(() => {
        if (canvas) canvas.style.display = 'none';
        if (placeholder) placeholder.style.display = 'block';
      });
  }

  async _onPrimaryClick() {
    if (this._currentStep === 0 && this._selectedFile) {
      this._goToStep(1);
    } else if (this._currentStep === 2 && this._scanResult) {
      const r = this._scanResult;
      if (this._hasUncertainItems) {
        const cb = this._body.querySelector('#rx-confirm-uncertain');
        if (cb && !cb.checked) {
          showToast('Please check the review confirmation box for uncertain items before saving.');
          cb.focus();
          return;
        }
      }
      this._primaryBtn.disabled = true;
      this._primaryBtn.textContent = 'Saving…';
      try {
        if (apiClient.role === 'clinician') {
          await apiClient.approvePrescriptionScan(r.scan_id);
        } else {
          await apiClient.savePrescriptionScan(r.scan_id, Boolean(this._hasUncertainItems));
        }
        await this.onComplete(r);
        this.close();
      } catch (err) {
        showToast(err.message || 'Unable to save prescription.');
        this._primaryBtn.disabled = false;
        this._primaryBtn.textContent = apiClient.role === 'clinician'
          ? 'Verify & Approve Prescription'
          : 'Save for Clinician Review';
      }
    } else if (this._currentStep === -1) {
      this._goToStep(0);
    }
  }

  _onSecondaryClick() {
    this.close();
  }

  _pillBadge(label, value, colour) {
    return `<div style="padding:5px 12px;background:${colour}18;border:1px solid ${colour}44;
              border-radius:20px;font-size:.78rem;color:${colour};">
              <strong>${escapeHtml(value)}</strong>&nbsp;${escapeHtml(label)}</div>`;
  }

  _tag(text, bg, colour) {
    return `<span style="font-size:.72rem;padding:2px 8px;border-radius:10px;
                         background:${bg};color:${colour};">${escapeHtml(text)}</span>`;
  }

  close() {
    this._stopCameraStream();
    if (this._previewObjectUrl) {
      URL.revokeObjectURL(this._previewObjectUrl);
      this._previewObjectUrl = null;
    }
    this._overlay.remove();
  }
}
