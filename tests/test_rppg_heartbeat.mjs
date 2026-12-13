import test from 'node:test';
import assert from 'node:assert/strict';

import {
  denoiseStepJumps,
  resampleUniformRgb,
  smoothnessPriorsDetrend
} from '../src/rppg/heartbeat/filters.js';
import { analyzeCardiacSpectrum } from '../src/rppg/heartbeat/fft.js';
import {
  extractChromBvp,
  extractGreenBvp,
  extractJadeIcaBvp,
  extractPcaBvp,
  extractPosBvp
} from '../src/rppg/heartbeat/algorithms.js';
import { extractHrvMetrics } from '../src/rppg/heartbeat/hrv.js';
import { samplePolygonRgb } from '../src/rppg/heartbeat/roiExtractor.js';
import { RppgEngine } from '../src/rppg/heartbeat/rppgEngine.js';

function makePulseRgbSignals(bpm, seconds = 8, fs = 30, motionHz = 0.25) {
  const n = Math.round(seconds * fs);
  const f = bpm / 60;
  const r = new Float64Array(n);
  const g = new Float64Array(n);
  const b = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    const t = i / fs;
    const pulse = Math.sin(2 * Math.PI * f * t) + 0.25 * Math.sin(4 * Math.PI * f * t);
    const motion = Math.sin(2 * Math.PI * motionHz * t);
    r[i] = 205 - 0.35 * pulse + 1.5 * motion;
    g[i] = 162 - 1.15 * pulse + 1.4 * motion;
    b[i] = 140 - 0.25 * pulse + 1.3 * motion;
  }
  return { r, g, b };
}

test('filters: denoiseStepJumps, resampleUniformRgb, and smoothnessPriorsDetrend preserve pulse', () => {
  const timestamps = [];
  const r = [];
  const g = [];
  const b = [];
  const jumps = [];

  for (let i = 0; i < 160; i += 1) {
    const tMs = i * 40 + (i % 2 === 0 ? 4 : -4); // jittery ~25 Hz
    timestamps.push(tMs);
    const pulse = Math.sin(2 * Math.PI * (72 / 60) * (tMs / 1000));
    const step = i >= 80 ? 25 : 0;
    r.push(200 + step);
    g.push(160 - 1.5 * pulse + step);
    b.push(140 + step);
    jumps.push(i === 80);
  }

  const uniform = resampleUniformRgb(timestamps, r, g, b, jumps, 30);
  const cleanG = denoiseStepJumps(uniform.g, uniform.rescanJumps);
  const detrended = smoothnessPriorsDetrend(cleanG, 63);
  const spec = analyzeCardiacSpectrum(detrended, 30, 4096);
  assert.ok(spec.bpm !== null && Math.abs(spec.bpm - 72) <= 2, `Expected ~72 BPM, got ${spec.bpm}`);
});

test('all 5 rPPG algorithms (POS, CHROM, JADE ICA, PCA, Green) recover ~78 BPM', () => {
  const { r, g, b } = makePulseRgbSignals(78, 8, 30);
  const resPos = extractPosBvp(r, g, b, 30);
  const resChrom = extractChromBvp(r, g, b, 30);
  const resJade = extractJadeIcaBvp(r, g, b, 30);
  const resPca = extractPcaBvp(r, g, b, 30);
  const resGreen = extractGreenBvp(g, 30);

  for (const res of [resPos, resChrom, resJade, resPca, resGreen]) {
    assert.ok(res.spectral.bpm !== null, `${res.algorithm} failed to estimate BPM`);
    assert.ok(
      Math.abs(res.spectral.bpm - 78) <= 3,
      `${res.algorithm} expected ~78 BPM, got ${res.spectral.bpm}`
    );
  }
});

test('HRV metrics compute plausible IBI/RMSSD/SDNN on clean 60 BPM waveform', () => {
  const fs = 30;
  const n = fs * 8;
  const sig = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    sig[i] = Math.sin(2 * Math.PI * 1.0 * (i / fs)); // 60 BPM => 1000 ms IBI
  }
  const hrv = extractHrvMetrics(sig, fs, 60);
  assert.ok(hrv.meanIbiMs !== null && Math.abs(hrv.meanIbiMs - 1000) <= 30);
  assert.ok(hrv.rmssdMs !== null && hrv.rmssdMs < 20);
});

test('roiExtractor rejects blown-out glare and dark shadow pixels cleanly', () => {
  const width = 40;
  const height = 40;
  const data = new Uint8ClampedArray(width * height * 4);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const p = (y * width + x) * 4;
      const isGlare = x < 10;
      data[p] = isGlare ? 250 : 200;
      data[p + 1] = isGlare ? 250 : 160;
      data[p + 2] = isGlare ? 250 : 140;
      data[p + 3] = 255;
    }
  }
  const sample = samplePolygonRgb({ width, height, data }, [
    { x: 0, y: 0 },
    { x: 39, y: 0 },
    { x: 39, y: 39 },
    { x: 0, y: 39 }
  ]);
  assert.ok(sample !== null);
  assert.ok(sample.glareRatio > 0.15);
  assert.ok(Math.abs(sample.g - 160) < 2);
});

test('RppgEngine fuses Forehead + Left/Right Cheek ROIs and tracks BPM & searching state', () => {
  const engine = new RppgEngine();
  const fps = 30;
  const targetBpm = 74;
  const freqHz = targetBpm / 60;

  for (let i = 0; i < fps * 7; i += 1) {
    const tSec = i / fps;
    const pulse = Math.sin(2 * Math.PI * freqHz * tSec);
    const makeRoi = (gain) => ({
      r: 205 - gain * 0.35 * pulse,
      g: 162 - gain * 1.15 * pulse,
      b: 140 - gain * 0.25 * pulse,
      pixelCount: 640,
      glareRatio: 0.02,
      meanLuma: 165
    });
    engine.pushFrame({
      timestampMs: i * (1000 / fps),
      forehead: makeRoi(1.2),
      leftCheek: makeRoi(1.0),
      rightCheek: makeRoi(0.95),
      motionScore: 0.002,
      faceDetected: true,
      rescanJump: false
    });
  }

  const metrics = engine.computeMetrics();
  assert.equal(metrics.trackingState, 'locked');
  assert.ok(metrics.bpm !== null && Math.abs(metrics.bpm - targetBpm) <= 3, `Got ${metrics.bpm}`);
  assert.ok(metrics.confidence >= 60, `Expected high confidence, got ${metrics.confidence}`);
  assert.ok(metrics.roiQualities.forehead >= 50);

  engine.reset();
  const empty = engine.computeMetrics();
  assert.equal(empty.trackingState, 'searching');
  assert.equal(empty.bpm, null);
});
