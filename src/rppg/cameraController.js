import { extractForeheadRoiGreenAndLuma, bandpassDetrend, estimateBpmAndQuality } from './signalProcessor.js';

/**
 * Isolated controller for Innovation 02 camera or simulated signal capture.
 */
export class RppgCameraController {
  constructor({ onSample, onPreflight, onComplete, onError }) {
    this.onSample = onSample;
    this.onPreflight = onPreflight;
    this.onComplete = onComplete;
    this.onError = onError;
    this.stream = null;
    this.rafId = null;
    this.simTimer = null;
    this.rawSamples = [];
    this.lumaHistory = [];
    this.running = false;
  }

  async startCamera(videoEl) {
    this.stop();
    if (!navigator.mediaDevices?.getUserMedia) {
      this.onError('Camera API unavailable in this browser. Use Guided Simulation Mode below.');
      return false;
    }
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 400 }, frameRate: { ideal: 30 } },
        audio: false
      });
      videoEl.srcObject = this.stream;
      await videoEl.play();
      this.running = true;
      this.rawSamples = [];
      this.lumaHistory = [];

      const offscreen = document.createElement('canvas');
      offscreen.width = 320;
      offscreen.height = 200;
      const ctx = offscreen.getContext('2d', { willReadFrequently: true });
      const startTime = performance.now();
      const durationMs = 12000;

      const tick = () => {
        if (!this.running) return;
        ctx.drawImage(videoEl, 0, 0, offscreen.width, offscreen.height);
        const { greenMean, lumaMean } = extractForeheadRoiGreenAndLuma(ctx, offscreen.width, offscreen.height);
        this.rawSamples.push(greenMean);
        this.lumaHistory.push(lumaMean);

        const lightingOk = lumaMean >= 55 && lumaMean <= 225;
        const recentLuma = this.lumaHistory.slice(-10);
        const lumaDelta = recentLuma.length > 1 ? Math.max(...recentLuma) - Math.min(...recentLuma) : 0;
        const stillnessOk = lumaDelta < 18;
        this.onPreflight({ lightingOk, stillnessOk, lumaMean: Math.round(lumaMean), mode: 'Live Camera' });

        const filtered = bandpassDetrend(this.rawSamples);
        const elapsed = performance.now() - startTime;
        const progress = Math.min(100, Math.round((elapsed / durationMs) * 100));
        this.onSample(filtered.slice(-150), progress);

        if (elapsed >= durationMs) {
          const result = estimateBpmAndQuality(filtered, 30);
          this.stop();
          this.onComplete({ ...result, mode: 'Live Camera (Prototype)' });
          return;
        }
        this.rafId = requestAnimationFrame(tick);
      };

      this.rafId = requestAnimationFrame(tick);
      return true;
    } catch (err) {
      this.onError(`Camera access declined or unavailable (${err.message}). You can run Guided Simulation Mode instead.`);
      return false;
    }
  }

  startSimulation() {
    this.stop();
    this.running = true;
    this.rawSamples = [];
    const targetBpm = 72 + Math.floor(Math.random() * 8);
    const freqHz = targetBpm / 60;
    const fps = 30;
    const totalFrames = fps * 8;
    let frame = 0;

    this.onPreflight({ lightingOk: true, stillnessOk: true, lumaMean: 138, mode: 'Simulated Signal Demo' });

    this.simTimer = setInterval(() => {
      if (!this.running) return;
      const t = frame / fps;
      const pulse =
        Math.sin(2 * Math.PI * freqHz * t) * 1.4 +
        0.45 * Math.sin(4 * Math.PI * freqHz * t) +
        (Math.random() - 0.5) * 0.25;
      this.rawSamples.push(120 + pulse);
      frame += 1;

      const filtered = bandpassDetrend(this.rawSamples, 3, 18);
      const progress = Math.min(100, Math.round((frame / totalFrames) * 100));
      this.onSample(filtered.slice(-150), progress);

      if (frame >= totalFrames) {
        const result = estimateBpmAndQuality(filtered, fps);
        this.stop();
        this.onComplete({
          bpm: result.bpm ?? targetBpm,
          sqiScore: result.sqiScore || 0.86,
          sqiLabel: result.sqiLabel.startsWith('Collecting') ? 'Good (0.86)' : result.sqiLabel,
          mode: 'Simulated Signal Demo'
        });
      }
    }, 33);
  }

  stop() {
    this.running = false;
    if (this.rafId) cancelAnimationFrame(this.rafId);
    if (this.simTimer) clearInterval(this.simTimer);
    this.rafId = null;
    this.simTimer = null;
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
  }
}
