/**
 * Touchless Heart Rate (rPPG) Scanner Page
 * Embeds the exact Pulse Studio (Heart-Rate-Detection-master) MediaPipe + 5-Algorithm Ensemble
 * application inside an isolated same-origin frame, and wires live BPM saving into SUB ROSA.
 */

import { escapeHtml, renderTrendChartSvg, showToast } from '../../utils/dom.js';
import { renderSafetyBanner } from '../../components/SafetyBanner.js';
import { apiClient } from '../../services/apiClient.js';

let syncTimer = null;
let activeIframe = null;

export function cleanupTouchlessScannerPage() {
  if (syncTimer) {
    clearInterval(syncTimer);
    syncTimer = null;
  }
  if (activeIframe) {
    try {
      activeIframe.src = 'about:blank';
    } catch {
      // ignore
    }
    activeIframe = null;
  }
}

export function renderTouchlessScannerPage(state) {
  const latest = state.rppgMeasurements?.[0];

  return `
    ${renderSafetyBanner('default', 'Pulse Studio Touchless rPPG: Runs 100% locally in your browser using MediaPipe 478-landmark multi-ROI tracking (Forehead + Left/Right Cheek) and POS/CHROM/JADE ICA/PCA/Green consensus. Video never leaves your device. Non-diagnostic estimate only.')}

    <section class="surface-card" style="padding:var(--space-4);margin-block-end:var(--space-5);" aria-labelledby="hb-sync-heading">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:var(--space-3);flex-wrap:wrap;">
        <div>
          <h1 id="hb-sync-heading" class="card-title" style="font-size:var(--text-lg);">
            Pulse Studio — Touchless Heart Rate &amp; HRV Scanner
          </h1>
          <p class="card-subtitle" id="hb-live-sync-status">
            Waiting for live BPM lock in Pulse Studio below... (Latest saved: ${latest ? `${escapeHtml(latest.bpm)} BPM*` : 'none'})
          </p>
        </div>

        <form id="hb-save-form" style="display:flex;align-items:center;gap:var(--space-2);flex-wrap:wrap;">
          <label for="hb-ref-bpm" class="sr-only">Pulse Oximeter Reference BPM</label>
          <input class="field__input" id="hb-ref-bpm" type="number" min="35" max="220"
            placeholder="Ref Ox BPM (opt)" style="width:150px;">
          <button type="submit" class="btn btn--primary btn--sm" id="hb-save-btn">
            Save BPM to Dashboard
          </button>
        </form>
      </div>
    </section>

    <section class="surface-card" style="padding:var(--space-2);background:#020617;border-color:#1e293b;margin-block-end:var(--space-5);">
      <iframe
        id="pulse-studio-frame"
        title="Pulse Studio Touchless Camera rPPG Monitor"
        src="./src/rppg/heartbeat/pulse-studio/index.html?v=4"
        allow="camera; microphone; fullscreen"
        style="width:100%;height:880px;border:0;border-radius:var(--radius-md);background:#020617;display:block;">
      </iframe>
    </section>

    <section class="surface-card">
      <div class="card-header">
        <h2 class="card-title">Saved SUB ROSA Pulse History &amp; Calibration</h2>
      </div>
      ${renderTrendChartSvg(state.rppgMeasurements)}
      <div class="data-table-wrap" style="margin-block-start:var(--space-3);">
        <table class="data-table">
          <thead>
            <tr><th>Time</th><th>rPPG BPM*</th><th>Quality</th><th>Mode</th><th>Ref</th></tr>
          </thead>
          <tbody>
            ${(state.rppgMeasurements || [])
              .slice(0, 6)
              .map(
                (m) => `<tr>
                  <td>${escapeHtml(m.timestamp)}</td>
                  <td><strong>${escapeHtml(m.bpm)}</strong></td>
                  <td>${escapeHtml(m.sqi)}</td>
                  <td>${escapeHtml(m.mode)}</td>
                  <td>${m.referenceBpm ? `${escapeHtml(m.referenceBpm)} BPM` : '—'}</td>
                </tr>`
              )
              .join('')}
          </tbody>
        </table>
      </div>
    </section>
  `;
}

function readPulseStudioTelemetry(iframe) {
  try {
    const doc = iframe?.contentDocument;
    if (!doc) return null;

    const bpmEl = doc.querySelector('.text-5xl.font-bold');
    const bpmText = bpmEl?.textContent?.trim() || '';
    const bpm = /^\d+$/.test(bpmText) ? Number(bpmText) : null;

    let sqi = null;
    for (const span of doc.querySelectorAll('span')) {
      const txt = span.textContent?.trim() || '';
      if (/^\d+%$/.test(txt)) {
        const parentTxt = span.parentElement?.textContent || '';
        if (parentTxt.includes('Signal Quality')) {
          sqi = Number(txt.replace('%', ''));
          break;
        }
      }
    }

    const methodEl = doc.querySelector('span.uppercase.text-emerald-400');
    const method = methodEl?.textContent?.trim()?.toUpperCase() || 'AUTO';

    return { bpm, sqi, method };
  } catch {
    return null;
  }
}

export function bindTouchlessScannerPage(root, store) {
  cleanupTouchlessScannerPage();

  const iframe = root.querySelector('#pulse-studio-frame');
  const statusEl = root.querySelector('#hb-live-sync-status');
  const saveBtn = root.querySelector('#hb-save-btn');
  activeIframe = iframe;

  let latestTelemetry = null;

  syncTimer = setInterval(() => {
    const t = readPulseStudioTelemetry(iframe);
    if (!t || t.bpm === null) return;
    latestTelemetry = t;
    if (statusEl) {
      const sqiTxt = t.sqi !== null ? ` • SQI ${t.sqi}%` : '';
      statusEl.textContent = `Live Pulse Studio Reading: ${t.bpm} BPM*${sqiTxt} (${t.method})`;
    }
    if (saveBtn) {
      saveBtn.textContent = `Save ${t.bpm} BPM to Dashboard`;
    }
  }, 500);

  root.querySelector('#hb-save-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const live = readPulseStudioTelemetry(iframe) || latestTelemetry;
    if (!live || !live.bpm) {
      showToast('Start a camera or video scan in Pulse Studio and wait ~5s for a BPM lock first.');
      return;
    }

    const sqiPct = live.sqi ?? 75;
    const sqiTier = sqiPct >= 70 ? 'Good' : sqiPct >= 45 ? 'Moderate' : 'Fair';
    const refVal = root.querySelector('#hb-ref-bpm')?.value;

    const payload = {
      bpm: live.bpm,
      sqi: `${sqiTier} (${(sqiPct / 100).toFixed(2)})`,
      mode: `Pulse Studio (${live.method})`,
      referenceBpm: refVal ? Number(refVal) : null
    };

    cleanupTouchlessScannerPage();

    if (store.getState().backendOnline) {
      const res = await apiClient.logRppg(payload);
      store.addRppgMeasurement(res.measurement);
    } else {
      store.addRppgMeasurement({
        id: `hr-${Date.now()}`,
        timestamp: new Date().toISOString().slice(0, 16).replace('T', ' '),
        ...payload
      });
    }
    showToast(`Saved ${payload.bpm} BPM* to Dashboard & Patient Log.`);
  });
}
