import { escapeHtml, renderTrendChartSvg, showToast } from '../utils/dom.js';
import { renderSafetyBanner } from '../components/SafetyBanner.js';
import { apiClient } from '../services/apiClient.js';

let activeController = null;

export function cleanupHeartRatePage() {
  if (activeController) {
    activeController.stop();
    activeController = null;
  }
}

export function renderHeartRatePage(state) {
  const latest = state.rppgMeasurements[0];

  return `
    ${renderSafetyBanner('default', 'Innovation 02 (Isolated Module): Camera-based rPPG provides an illustrative contactless estimate only. Never fabricated when camera/signal is unavailable. Validate against a clinical pulse oximeter or ECG.')}

    <div class="grid-split">
      <section class="surface-card" aria-labelledby="rppg-capture-heading">
        <div class="card-header">
          <div>
            <h1 id="rppg-capture-heading" class="card-title" style="font-size:var(--text-xl);">Contactless Heart-Rate Monitoring (rPPG)</h1>
            <p class="card-subtitle">Video stays locally in browser memory for ROI signal extraction and is never uploaded.</p>
          </div>
          <span class="badge badge--patient">Isolated rPPG Module</span>
        </div>

        <div class="rppg-stage" style="margin-block-end:var(--space-4);">
          <video id="rppg-video" class="rppg-video" playsinline muted></video>
          <div class="rppg-roi-guide" aria-hidden="true">
            <div class="rppg-roi-box">
              <div class="rppg-forehead-zone"></div>
            </div>
          </div>
          <div id="rppg-idle-overlay" style="position:absolute;inset:0;display:grid;place-items:center;background:rgba(248,250,252,0.88);padding:var(--space-4);text-align:center;">
            <div>
              <strong style="color:var(--color-navy-900);" id="rppg-status-headline">Align forehead inside the dashed ROI box</strong>
              <p class="card-subtitle" id="rppg-status-sub">Request camera access for live capture, or run the Synthetic Signal Pipeline Test below.</p>
            </div>
          </div>
        </div>

        <div style="display:flex;gap:var(--space-2);flex-wrap:wrap;margin-block-end:var(--space-4);">
          <button type="button" class="btn btn--primary" id="rppg-start-cam">Start Live Camera Capture</button>
          <button type="button" class="btn" id="rppg-start-sim">Run Synthetic Signal Test (Non-Clinical)</button>
          <button type="button" class="btn" id="rppg-stop-btn" disabled>Stop</button>
        </div>

        <div class="grid-3" style="margin-block-end:var(--space-4);">
          <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
            <div style="font-size:var(--text-xs);color:var(--color-text-muted);">Lighting Check</div>
            <strong id="rppg-light-status" style="font-size:var(--text-sm);">Waiting</strong>
          </div>
          <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
            <div style="font-size:var(--text-xs);color:var(--color-text-muted);">Stillness Check</div>
            <strong id="rppg-still-status" style="font-size:var(--text-sm);">Waiting</strong>
          </div>
          <div class="surface-card surface-card--subtle" style="padding:var(--space-3);">
            <div style="font-size:var(--text-xs);color:var(--color-text-muted);">Capture Progress</div>
            <strong id="rppg-progress-text" style="font-size:var(--text-sm);">0%</strong>
          </div>
        </div>

        <div>
          <div style="font-size:var(--text-xs);font-weight:600;color:var(--color-text-muted);margin-block-end:6px;">
            Filtered Pulse-Like Waveform (0.7–3.5 Hz physiological band)
          </div>
          <canvas id="rppg-wave-canvas" class="rppg-waveform-canvas" width="560" height="120" aria-label="Filtered rPPG pulse waveform"></canvas>
        </div>
      </section>

      <div style="display:flex;flex-direction:column;gap:var(--space-5);">
        <section class="surface-card surface-card--sky" aria-live="polite">
          <div class="card-header" style="margin-block-end:var(--space-2);">
            <h2 class="card-title">Estimated Pulse Output</h2>
            <span class="badge badge--demo" id="rppg-result-mode">${latest ? escapeHtml(latest.mode) : 'Ready'}</span>
          </div>
          <div style="display:flex;align-items:baseline;gap:var(--space-2);">
            <span id="rppg-bpm-value" style="font-size:2.5rem;font-weight:800;color:var(--color-navy-900);">${latest ? escapeHtml(latest.bpm) : '—'}</span>
            <span style="font-weight:700;color:var(--color-text-secondary);">BPM*</span>
          </div>
          <p class="card-subtitle" id="rppg-sqi-value">
            Signal Quality: ${latest ? escapeHtml(latest.sqi) : 'Run a live capture to assess signal quality'}
          </p>

          <form id="rppg-log-form" style="margin-block-start:var(--space-4);display:flex;flex-direction:column;gap:var(--space-3);">
            <div class="field">
              <label class="field__label" for="rppg-ref-bpm">Clinical Reference Device Comparison (Pulse Oximeter BPM)</label>
              <input class="field__input" id="rppg-ref-bpm" type="number" min="35" max="220" placeholder="e.g., 73">
            </div>
            <button type="submit" class="btn btn--primary btn--sm" id="rppg-save-btn">Save Latest Reading to Calibration Log</button>
          </form>
        </section>

        <section class="surface-card">
          <div class="card-header">
            <h2 class="card-title">Measurement &amp; Calibration History</h2>
          </div>
          ${renderTrendChartSvg(state.rppgMeasurements)}
          <div class="data-table-wrap" style="margin-block-start:var(--space-3);">
            <table class="data-table">
              <thead>
                <tr><th>Time</th><th>rPPG BPM*</th><th>Quality</th><th>Ref Device</th></tr>
              </thead>
              <tbody>
                ${state.rppgMeasurements
                  .slice(0, 5)
                  .map(
                    (m) => `<tr>
                      <td>${escapeHtml(m.timestamp)}</td>
                      <td><strong>${escapeHtml(m.bpm)}</strong></td>
                      <td>${escapeHtml(m.sqi)}</td>
                      <td>${m.referenceBpm ? `${escapeHtml(m.referenceBpm)} BPM` : '—'}</td>
                    </tr>`
                  )
                  .join('')}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  `;
}

export async function bindHeartRatePage(root, store) {
  const { RppgCameraController } = await import('../rppg/cameraController.js');
  const videoEl = root.querySelector('#rppg-video');
  const overlay = root.querySelector('#rppg-idle-overlay');
  const headlineEl = root.querySelector('#rppg-status-headline');
  const subEl = root.querySelector('#rppg-status-sub');
  const startCamBtn = root.querySelector('#rppg-start-cam');
  const startSimBtn = root.querySelector('#rppg-start-sim');
  const stopBtn = root.querySelector('#rppg-stop-btn');
  const lightEl = root.querySelector('#rppg-light-status');
  const stillEl = root.querySelector('#rppg-still-status');
  const progressEl = root.querySelector('#rppg-progress-text');
  const bpmEl = root.querySelector('#rppg-bpm-value');
  const sqiEl = root.querySelector('#rppg-sqi-value');
  const modeEl = root.querySelector('#rppg-result-mode');
  const canvas = root.querySelector('#rppg-wave-canvas');
  const ctx = canvas?.getContext('2d');

  let pendingResult = null;

  const drawWave = (samples) => {
    if (!ctx || !canvas || samples.length < 2) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const maxAbs = Math.max(0.8, ...samples.map((v) => Math.abs(v)));
    ctx.strokeStyle = '#0d9488';
    ctx.lineWidth = 2.2;
    ctx.beginPath();
    samples.forEach((v, idx) => {
      const x = (idx / (samples.length - 1)) * canvas.width;
      const y = canvas.height / 2 - (v / maxAbs) * (canvas.height * 0.36);
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  };

  activeController = new RppgCameraController({
    onPreflight: ({ lightingOk, stillnessOk, lumaMean, mode }) => {
      if (lightEl) lightEl.textContent = lightingOk ? `Good (${lumaMean})` : `Adjust Light (${lumaMean})`;
      if (stillEl) stillEl.textContent = stillnessOk ? 'Steady' : 'Motion Detected';
      if (modeEl) modeEl.textContent = mode;
    },
    onSample: (samples, progress) => {
      if (progressEl) progressEl.textContent = `${progress}%`;
      drawWave(samples);
    },
    onComplete: ({ bpm, sqiLabel, mode }) => {
      if (stopBtn) stopBtn.disabled = true;
      if (overlay) overlay.hidden = false;
      pendingResult = bpm ? { bpm, sqi: sqiLabel, mode } : null;
      if (bpmEl) bpmEl.textContent = bpm ? String(bpm) : '—';
      if (sqiEl) {
        sqiEl.textContent = bpm
          ? `Signal Quality: ${sqiLabel} — Estimate only; verify against a clinical device.`
          : `Capture rejected (${sqiLabel}). No reliable BPM estimate produced.`;
      }
      showToast(bpm ? `Signal processed: ${bpm} BPM* (${sqiLabel})` : 'Low signal quality — no BPM shown.');
    },
    onError: (msg) => {
      if (stopBtn) stopBtn.disabled = true;
      if (overlay) overlay.hidden = false;
      if (headlineEl) headlineEl.textContent = 'Camera Unavailable — No Live BPM';
      if (subEl) subEl.textContent = msg;
      if (bpmEl) bpmEl.textContent = '—';
      if (modeEl) modeEl.textContent = 'Camera Unavailable';
      if (sqiEl) sqiEl.textContent = msg;
      showToast(msg);
    }
  });

  startCamBtn?.addEventListener('click', async () => {
    if (overlay) overlay.hidden = true;
    if (stopBtn) stopBtn.disabled = false;
    const ok = await activeController.startCamera(videoEl);
    if (!ok && overlay) overlay.hidden = false;
  });

  startSimBtn?.addEventListener('click', () => {
    if (overlay) overlay.hidden = false;
    if (stopBtn) stopBtn.disabled = false;
    activeController.startSimulation();
  });

  stopBtn?.addEventListener('click', () => {
    activeController?.stop();
    if (stopBtn) stopBtn.disabled = true;
    if (overlay) overlay.hidden = false;
    if (progressEl) progressEl.textContent = 'Stopped';
  });

  root.querySelector('#rppg-log-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const refVal = root.querySelector('#rppg-ref-bpm')?.value;
    if (!pendingResult || !pendingResult.bpm) {
      showToast('Complete a valid capture before saving to the calibration log.');
      return;
    }
    const entryPayload = {
      bpm: pendingResult.bpm,
      sqi: pendingResult.sqi,
      mode: pendingResult.mode,
      referenceBpm: refVal ? Number(refVal) : null
    };
    if (store.getState().backendOnline) {
      const res = await apiClient.logRppg(entryPayload);
      store.addRppgMeasurement(res.measurement);
    } else {
      store.addRppgMeasurement({
        id: `hr-${Date.now()}`,
        timestamp: new Date().toISOString().slice(0, 16).replace('T', ' '),
        ...entryPayload
      });
    }
    showToast('Reading saved to unified patient vitals & calibration log.');
  });
}
