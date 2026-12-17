import test from 'node:test';
import assert from 'node:assert/strict';

import {
  denoiseStepJumps,
  resampleUniformRgb,
  smoothnessPriorsDetrend,
  upsampleCubicCatmullRom
} from '../src/rppg/heartbeat/filters.js';
import { analyzeCardiacSpectrum } from '../src/rppg/heartbeat/fft.js';
import {
  extractChromBvp,
  extractGreenBvp,
  extractJadeIcaBvp,
  extractLgiBvp,
  extractOmitBvp,
  extractPcaBvp,
  extractPosBvp
} from '../src/rppg/heartbeat/algorithms.js';
import { extractHrvMetrics } from '../src/rppg/heartbeat/hrv.js';
import { computeFaceRoiBounds, samplePolygonRgb, srgbToLinear255 } from '../src/rppg/heartbeat/roiExtractor.js';
import {
  analyzeFrameSignal,
  isVirtualCameraLabel,
  pickPreferredPhysicalCamera
} from '../src/rppg/heartbeat/cameraSelect.js';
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

test('all 7 classical rPPG algorithms (POS, CHROM, OMIT, LGI, JADE ICA, PCA, Green) recover ~78 BPM', () => {
  const { r, g, b } = makePulseRgbSignals(78, 8, 30);
  const resPos = extractPosBvp(r, g, b, 30);
  const resChrom = extractChromBvp(r, g, b, 30);
  const resOmit = extractOmitBvp(r, g, b, 30);
  const resLgi = extractLgiBvp(r, g, b, 30);
  const resJade = extractJadeIcaBvp(r, g, b, 30);
  const resPca = extractPcaBvp(r, g, b, 30);
  const resGreen = extractGreenBvp(g, 30);

  for (const res of [resPos, resChrom, resOmit, resLgi, resJade, resPca, resGreen]) {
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

test('roiExtractor applies sRGB linearization, YCbCr skin masking, and 3x2 sub-patch outlier filtering', () => {
  assert.ok(Math.abs(srgbToLinear255(0) - 0) < 1e-6);
  assert.ok(Math.abs(srgbToLinear255(255) - 255) < 1e-6);
  assert.ok(srgbToLinear255(160) < 100 && srgbToLinear255(160) > 80);

  const width = 90;
  const height = 60;
  const data = new Uint8ClampedArray(width * height * 4);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const p = (y * width + x) * 4;
      // Inject non-skin blue/green hair/glasses outlier block in top-left 3x2 cell
      const isOutlier = x < 30 && y < 30;
      data[p] = isOutlier ? 30 : 200;
      data[p + 1] = isOutlier ? 80 : 160;
      data[p + 2] = isOutlier ? 170 : 140;
      data[p + 3] = 255;
    }
  }
  const sample = samplePolygonRgb({ width, height, data }, [
    { x: 0, y: 0 },
    { x: 89, y: 0 },
    { x: 89, y: 59 },
    { x: 0, y: 59 }
  ]);
  assert.ok(sample !== null);
  assert.ok(Math.abs(sample.g - 160) < 1, `Expected YCbCr skin mask to isolate skin g=160, got ${sample.g}`);
  assert.ok(Math.abs(sample.gLin - srgbToLinear255(160)) < 2);
  assert.ok(sample.skinRatio > 0.7 && sample.subPatchCount >= 4);

  const bounds = computeFaceRoiBounds([{ x: 0.4, y: 0.2 }, { x: 0.6, y: 0.5 }], 1280, 720, 10);
  assert.ok(bounds.width > 100 && bounds.height > 100 && bounds.x >= 0 && bounds.y >= 0);
});

test('upsampleCubicCatmullRom refines 30 Hz sine wave cleanly and RppgEngine tracks 25s HRV buffer', () => {
  const fs = 30;
  const n = fs * 6;
  const sig = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    sig[i] = Math.sin(2 * Math.PI * (70 / 60) * (i / fs));
  }
  const up = upsampleCubicCatmullRom(sig, 8);
  assert.equal(up.length, (n - 1) * 8 + 1);

  const engine = new RppgEngine();
  const targetBpm = 72;
  const freqHz = targetBpm / 60;
  for (let i = 0; i < fs * 16; i += 1) {
    const tSec = i / fs;
    const pulse = Math.sin(2 * Math.PI * freqHz * tSec);
    const makeRoi = (gain) => ({
      r: 205 - gain * 0.35 * pulse,
      g: 162 - gain * 1.15 * pulse,
      b: 140 - gain * 0.25 * pulse,
      rLin: srgbToLinear255(205) - gain * 0.35 * pulse,
      gLin: srgbToLinear255(162) - gain * 1.15 * pulse,
      bLin: srgbToLinear255(140) - gain * 0.25 * pulse,
      pixelCount: 900,
      glareRatio: 0.01,
      meanLuma: 165
    });
    engine.pushFrame({
      timestampMs: i * (1000 / fs),
      forehead: makeRoi(1.2),
      leftCheek: makeRoi(1.0),
      rightCheek: makeRoi(0.95),
      motionScore: 0.001,
      faceDetected: true,
      rescanJump: false
    });
  }

  const metrics = engine.computeMetrics();
  assert.ok(metrics.bpm !== null && Math.abs(metrics.bpm - targetBpm) <= 3);
  assert.ok(metrics.hrvWindowSeconds >= 14, `Expected >14s HRV buffer, got ${metrics.hrvWindowSeconds}`);
  assert.ok(metrics.meanIbiMs !== null && Math.abs(metrics.meanIbiMs - 833) <= 35);
});

test('cameraSelect prefers physical RGB webcam over Camo/virtual/IR cameras and flags grey placeholders', () => {
  assert.equal(isVirtualCameraLabel('Camo'), true);
  assert.equal(isVirtualCameraLabel('Integrated Webcam'), false);

  const devices = [
    { deviceId: 'cam-camo', label: 'Camo' },
    { deviceId: 'cam-ir', label: 'Integrated IR Camera' },
    { deviceId: 'cam-rgb', label: 'Integrated Webcam (04f2:b72b)' }
  ];
  const preferred = pickPreferredPhysicalCamera(devices, 'user');
  assert.equal(preferred?.deviceId, 'cam-rgb');

  const unlabelled = pickPreferredPhysicalCamera([{ deviceId: '1', label: '' }], 'user');
  assert.equal(unlabelled, null);

  const w = 32;
  const h = 32;
  const greyBuf = new Uint8ClampedArray(w * h * 4);
  for (let i = 0; i < greyBuf.length; i += 4) {
    greyBuf[i] = 138;
    greyBuf[i + 1] = 138;
    greyBuf[i + 2] = 138;
    greyBuf[i + 3] = 255;
  }
  const first = analyzeFrameSignal({ width: w, height: h, data: greyBuf }, null);
  const second = analyzeFrameSignal({ width: w, height: h, data: greyBuf }, first.samples);
  assert.equal(second.isStaticPlaceholder, true);
  assert.equal(second.isMonochromeStatic, true);

  const liveBuf = new Uint8ClampedArray(w * h * 4);
  for (let i = 0; i < liveBuf.length; i += 4) {
    liveBuf[i] = 195;
    liveBuf[i + 1] = 152;
    liveBuf[i + 2] = 128;
    liveBuf[i + 3] = 255;
  }
  const live = analyzeFrameSignal({ width: w, height: h, data: liveBuf }, second.samples);
  assert.equal(live.isStaticPlaceholder, false);
});

test('RppgEngine suppresses 0.95 Hz motion/AWB flicker and tracks genuine 68 -> 92 BPM transitions cleanly', () => {
  let seed = 2026;
  const rand = () => {
    seed = (1664525 * seed + 1013904223) >>> 0;
    return seed / 4294967296;
  };

  const engine = new RppgEngine();
  const w = 60;
  const h = 40;
  const poly = [
    { x: 0, y: 0 },
    { x: 59, y: 0 },
    { x: 59, y: 39 },
    { x: 0, y: 39 }
  ];
  const bpms = [];

  for (let i = 0; i < 30 * 18; i += 1) {
    const t = i / 30;
    const pulse = Math.sin(2 * Math.PI * (74 / 60) * t) + 0.35 * Math.sin(4 * Math.PI * (74 / 60) * t);
    const nod = 2.8 * Math.sin(2 * Math.PI * 0.95 * t) + 1.6 * Math.sin(2 * Math.PI * 1.9 * t);
    const awbR = 1 + 0.008 * Math.sin(2 * Math.PI * 0.45 * t);
    const awbB = 1 - 0.007 * Math.sin(2 * Math.PI * 0.55 * t);
    const patchShadow = 132 + 5 * Math.sin(2 * Math.PI * 1.15 * t);

    const makePatchySample = (dcShift, pulseGain) => {
      const data = new Uint8ClampedArray(w * h * 4);
      const qErr = (rand() - 0.5) * 0.4;
      for (let y = 0; y < h; y += 1) {
        for (let x = 0; x < w; x += 1) {
          const p = (y * w + x) * 4;
          const baseScale = x < 20 && y < 20 ? patchShadow / 160 : dcShift;
          data[p] = Math.max(0, Math.min(255, Math.round(198 * awbR * baseScale + nod - pulseGain * 0.14 * pulse + qErr)));
          data[p + 1] = Math.max(0, Math.min(255, Math.round(156 * baseScale + nod * 0.95 - pulseGain * 0.38 * pulse + qErr)));
          data[p + 2] = Math.max(0, Math.min(255, Math.round(134 * awbB * baseScale + nod * 0.85 - pulseGain * 0.09 * pulse + qErr)));
          data[p + 3] = 255;
        }
      }
      return samplePolygonRgb({ width: w, height: h, data }, poly);
    };

    engine.pushFrame({
      timestampMs: i * (1000 / 30) + (rand() - 0.5) * 5,
      forehead: makePatchySample(1.0, 1.0),
      leftCheek: makePatchySample(0.95, 0.85),
      rightCheek: makePatchySample(0.92, 0.85),
      motionScore: 0.006,
      faceDetected: true,
      rescanJump: false
    });

    if (i >= 150 && i % 10 === 0) {
      const m = engine.computeMetrics();
      if (m.bpm !== null) bpms.push(m.bpm);
    }
  }

  assert.ok(bpms.length >= 20);
  const mae = bpms.reduce((acc, v) => acc + Math.abs(v - 74), 0) / bpms.length;
  const maxStepJump = Math.max(0, ...bpms.slice(1).map((v, idx) => Math.abs(v - bpms[idx])));
  assert.ok(mae <= 1.5, `Expected MAE <= 1.5 BPM under motion/AWB flicker, got ${mae}`);
  assert.ok(maxStepJump <= 2, `Expected smooth BPM output (max jump <= 2), got ${maxStepJump}`);

  // Step transition responsiveness: 68 -> 92 BPM
  const rampEngine = new RppgEngine();
  let phase = 0;
  let lastBpm = null;
  for (let i = 0; i < 30 * 30; i += 1) {
    const t = i / 30;
    const targetBpm = t < 12 ? 68 : 92;
    phase += (2 * Math.PI * (targetBpm / 60)) / 30;
    const pulse = Math.sin(phase) + 0.3 * Math.sin(2 * phase);
    const makeRoi = (gain) => ({
      rLin: srgbToLinear255(200) - gain * 0.25 * pulse,
      gLin: srgbToLinear255(158) - gain * 0.85 * pulse,
      bLin: srgbToLinear255(132) - gain * 0.20 * pulse,
      pixelCount: 700,
      glareRatio: 0.02,
      meanLuma: 162
    });
    rampEngine.pushFrame({
      timestampMs: i * (1000 / 30),
      forehead: makeRoi(1.1),
      leftCheek: makeRoi(0.95),
      rightCheek: makeRoi(0.9),
      motionScore: 0.002,
      faceDetected: true,
      rescanJump: false
    });
    if (i % 15 === 0) lastBpm = rampEngine.computeMetrics().bpm;
  }
  assert.ok(lastBpm !== null && Math.abs(lastBpm - 92) <= 4, `Expected transition near 92 BPM, got ${lastBpm}`);
});

test('analyzeCardiacSpectrum prevents 42-54 BPM respiratory sway from stealing 90 BPM fundamental', () => {
  const fs = 30;
  const n = 300;
  const sig = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    const t = i / fs;
    sig[i] =
      1.0 * Math.sin(2 * Math.PI * (90 / 60) * t) +
      0.25 * Math.sin(4 * Math.PI * (90 / 60) * t) +
      0.78 * Math.sin(2 * Math.PI * (45 / 60) * t);
  }
  const spec = analyzeCardiacSpectrum(sig, fs, 4096, null);
  assert.ok(spec.bpm !== null && Math.abs(spec.bpm - 90) <= 1.5, `Expected ~90 BPM, got ${spec.bpm}`);
});
