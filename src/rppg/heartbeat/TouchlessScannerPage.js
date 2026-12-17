/**
 * Touchless Heart Rate (rPPG) Scanner Page
 * Embeds the Pulse Studio MediaPipe + Multi-ROI Ensemble (with sRGB linearization,
 * YCbCr sub-patches, POS/CHROM/OMIT/LGI/JADE-ICA, Kalman tracking & optional ONNX WebGPU)
 * inside a same-origin iframe, synced via postMessage with DOM fallback.
 */

import { escapeHtml, renderTrendChartSvg, showToast } from '../../utils/dom.js';
import { renderSafetyBanner } from '../../components/SafetyBanner.js';
import { apiClient } from '../../services/apiClient.js';

let syncTimer = null;
let messageHandler = null;
let activeIframe = null;

function renderHistorySectionInner(state) {
  return `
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
  `;
}

export function isPulseStudioMounted(root) {
  const frame = root?.querySelector('#pulse-studio-frame');
  return Boolean(frame && activeIframe && frame === activeIframe && frame.isConnected);
}

export function updateTouchlessScannerHistory(root, state) {
  const historyEl = root?.querySelector('#hb-history-section');
  if (historyEl) {
    historyEl.innerHTML = renderHistorySectionInner(state);
  }
}

export function cleanupTouchlessScannerPage() {
  if (syncTimer) {
    clearInterval(syncTimer);
    syncTimer = null;
  }
  if (messageHandler) {
    window.removeEventListener('message', messageHandler);
    messageHandler = null;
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
    ${renderSafetyBanner('default', 'Pulse Studio Touchless rPPG v2: Runs 100% locally in your browser using MediaPipe FaceLandmarker, sRGB-linearized YCbCr skin sub-patches, POS/CHROM/OMIT/LGI/JADE-ICA consensus, Kalman tracking, and optional ONNX WebGPU. Video never leaves your device. Non-diagnostic estimate only.')}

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
        src="./src/rppg/heartbeat/pulse-studio/index.html?v=9"
        allow="camera; microphone; fullscreen"
        style="width:100%;height:920px;border:0;border-radius:var(--radius-md);background:#020617;display:block;">
      </iframe>
    </section>

    <section class="surface-card" id="hb-history-section">
      ${renderHistorySectionInner(state)}
    </section>
  `;
}

function readPulseStudioTelemetryFallback(iframe) {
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
  let lastPostMessageAt = 0;

  const applyTelemetry = (t) => {
    if (!t || t.bpm === null || !Number.isFinite(t.bpm)) {
      if (latestTelemetry !== null) {
        latestTelemetry = null;
        const latestSaved = store.getState().rppgMeasurements?.[0];
        if (statusEl) {
          statusEl.textContent = `Waiting for live BPM lock in Pulse Studio below... (Latest saved: ${latestSaved ? `${latestSaved.bpm} BPM*` : 'none'})`;
        }
        if (saveBtn) {
          saveBtn.textContent = 'Save BPM to Dashboard';
        }
      }
      return;
    }

    latestTelemetry = t;
    if (statusEl) {
      const sqiTxt = t.sqi !== null && t.sqi !== undefined ? ` • SQI ${t.sqi}%` : '';
      const hrvTxt = t.hrvRmssdMs ? ` • RMSSD ${t.hrvRmssdMs} ms` : '';
      statusEl.textContent = `Live Pulse Studio Reading: ${t.bpm} BPM*${sqiTxt}${hrvTxt} (${t.method || 'AUTO'})`;
    }
    if (saveBtn) {
      saveBtn.textContent = `Save ${t.bpm} BPM to Dashboard`;
    }
  };

  messageHandler = (event) => {
    if (event.origin !== window.location.origin) return;
    if (!iframe?.contentWindow || event.source !== iframe.contentWindow) return;
    const data = event.data;
    if (!data || data.type !== 'pulse-studio:telemetry') return;
    lastPostMessageAt = Date.now();
    applyTelemetry({
      bpm: data.bpm,
      sqi: data.sqi,
      method: data.method || 'AUTO',
      hrvRmssdMs: data.hrvRmssdMs ?? null
    });
  };
  window.addEventListener('message', messageHandler);

  // Fallback polling only when postMessage hasn't updated recently
  syncTimer = setInterval(() => {
    if (Date.now() - lastPostMessageAt < 1200) return;
    const t = readPulseStudioTelemetryFallback(iframe);
    if (t) applyTelemetry(t);
  }, 600);

  root.querySelector('#hb-save-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const live = latestTelemetry || readPulseStudioTelemetryFallback(iframe);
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

    try {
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
    } catch (err) {
      showToast(`Failed to save reading: ${err.message}`);
    }
  });
}
