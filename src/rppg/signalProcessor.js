/**
 * SUB ROSA — Innovation 02: Isolated rPPG Signal Processor
 * Strictly independent from Innovation 01 document/AI workflows.
 * Uses variable-FPS resampling (30 Hz), zero-phase bandpass filtering, and
 * POS + CHROM + Green spectral consensus (4096-pt FFT) for accurate webcam BPM.
 */

import { extractChromBvp, extractGreenBvp, extractPosBvp } from './heartbeat/algorithms.js';
import { computeStd, resampleUniformRgb } from './heartbeat/filters.js';

const TARGET_FS = 30;

function getForeheadRoiRect(width, height) {
  // Matches `.rppg-roi-box` + `.rppg-forehead-zone` visual guide in components.css
  const rx = Math.floor(width * 0.39);
  const ry = Math.floor(height * 0.27);
  const rw = Math.max(8, Math.floor(width * 0.22));
  const rh = Math.max(8, Math.floor(height * 0.13));
  return { rx, ry, rw, rh };
}

export function extractForeheadRoiRgbAndLuma(ctx, width, height) {
  const { rx, ry, rw, rh } = getForeheadRoiRect(width, height);
  const frame = ctx.getImageData(rx, ry, rw, rh).data;

  let sumR = 0;
  let sumG = 0;
  let sumB = 0;
  let sumLuma = 0;
  let validCount = 0;
  let totalCount = 0;
  let glareCount = 0;

  let rawR = 0;
  let rawG = 0;
  let rawB = 0;
  let rawLuma = 0;

  for (let i = 0; i < frame.length; i += 8) {
    const r = frame[i];
    const g = frame[i + 1];
    const b = frame[i + 2];
    const luma = 0.299 * r + 0.587 * g + 0.114 * b;

    totalCount += 1;
    rawR += r;
    rawG += g;
    rawB += b;
    rawLuma += luma;

    const isGlare = r > 248 && g > 248 && b > 248;
    const isShadow = luma < 12;
    if (isGlare) glareCount += 1;
    if (!isGlare && !isShadow) {
      sumR += r;
      sumG += g;
      sumB += b;
      sumLuma += luma;
      validCount += 1;
    }
  }

  if (validCount >= 8) {
    return {
      r: sumR / validCount,
      g: sumG / validCount,
      b: sumB / validCount,
      greenMean: sumG / validCount,
      lumaMean: sumLuma / validCount,
      pixelCount: validCount,
      glareRatio: totalCount ? glareCount / totalCount : 0
    };
  }

  return {
    r: totalCount ? rawR / totalCount : 0,
    g: totalCount ? rawG / totalCount : 0,
    b: totalCount ? rawB / totalCount : 0,
    greenMean: totalCount ? rawG / totalCount : 0,
    lumaMean: totalCount ? rawLuma / totalCount : 0,
    pixelCount: totalCount,
    glareRatio: totalCount ? glareCount / totalCount : 0
  };
}

export function extractForeheadRoiGreenAndLuma(ctx, width, height) {
  const { greenMean, lumaMean } = extractForeheadRoiRgbAndLuma(ctx, width, height);
  return { greenMean, lumaMean };
}

export function bandpassDetrend(samples, shortWin = 4, longWin = 22) {
  if (samples.length < longWin) return samples.map(() => 0);
  const out = [];
  for (let i = 0; i < samples.length; i += 1) {
    const sStart = Math.max(0, i - shortWin + 1);
    const lStart = Math.max(0, i - longWin + 1);
    const shortSlice = samples.slice(sStart, i + 1);
    const longSlice = samples.slice(lStart, i + 1);
    const shortAvg = shortSlice.reduce((a, b) => a + b, 0) / shortSlice.length;
    const longAvg = longSlice.reduce((a, b) => a + b, 0) / longSlice.length;
    out.push(shortAvg - longAvg);
  }
  return out;
}

export function estimateBpmAndQuality(filteredSamples, fps = 30) {
  if (filteredSamples.length < fps * 4) {
    return { bpm: null, sqiScore: 0, sqiLabel: 'Collecting...' };
  }

  // Peak detection with physiological refractory period (~0.35s => max ~171 BPM)
  const minPeakDistance = Math.floor(fps * 0.35);
  const mean = filteredSamples.reduce((a, b) => a + b, 0) / filteredSamples.length;
  const variance =
    filteredSamples.reduce((acc, v) => acc + (v - mean) ** 2, 0) / filteredSamples.length;
  const std = Math.sqrt(variance);

  if (std < 0.0001) {
    return { bpm: null, sqiScore: 0.15, sqiLabel: 'Low (Flat Signal)' };
  }

  const peaks = [];
  for (let i = 2; i < filteredSamples.length - 2; i += 1) {
    const v = filteredSamples[i];
    if (
      v > mean + std * 0.25 &&
      v > filteredSamples[i - 1] &&
      v >= filteredSamples[i + 1]
    ) {
      if (peaks.length === 0 || i - peaks[peaks.length - 1] >= minPeakDistance) {
        peaks.push(i);
      }
    }
  }

  if (peaks.length < 3) {
    return { bpm: null, sqiScore: 0.35, sqiLabel: 'Low (Insufficient Peaks)' };
  }

  const intervals = [];
  for (let i = 1; i < peaks.length; i += 1) {
    intervals.push((peaks[i] - peaks[i - 1]) / fps);
  }
  const avgInterval = intervals.reduce((a, b) => a + b, 0) / intervals.length;
  const bpm = Math.round(60 / avgInterval);

  if (bpm < 42 || bpm > 190) {
    return { bpm: null, sqiScore: 0.3, sqiLabel: 'Low (Out of Physiological Band)' };
  }

  const intervalVar =
    intervals.reduce((acc, dt) => acc + (dt - avgInterval) ** 2, 0) / intervals.length;
  const jitter = Math.sqrt(intervalVar) / avgInterval;
  const sqiScore = Math.max(0.2, Math.min(0.95, Number((1 - jitter * 1.4).toFixed(2))));

  const sqiLabel =
    sqiScore >= 0.78 ? `Good (${sqiScore})` : sqiScore >= 0.58 ? `Moderate (${sqiScore})` : `Low (${sqiScore})`;

  return { bpm, sqiScore, sqiLabel };
}

function weightedMedian(items) {
  if (!items.length) return null;
  const sorted = [...items].sort((a, b) => a.bpm - b.bpm);
  const totalW = sorted.reduce((acc, it) => acc + it.weight, 0);
  if (totalW <= 0) return sorted[Math.floor(sorted.length / 2)].bpm;
  let cum = 0;
  for (const it of sorted) {
    cum += it.weight;
    if (cum >= totalW / 2) return it.bpm;
  }
  return sorted[sorted.length - 1].bpm;
}

/**
 * Computes BPM, SQI, and normalized BVP waveform from timestamped camera RGB samples.
 * Resamples variable-FPS webcam frames onto a 30 Hz uniform grid before running
 * POS, CHROM, and Green FFT consensus.
 */
export function estimateCameraPulse({ timestampsMs, r, g, b, priorBpm = null }) {
  const count = timestampsMs?.length || 0;
  if (count < 45) {
    return { bpm: null, sqiScore: 0, sqiLabel: 'Collecting...', waveform: [], measuredFps: 0, algorithm: 'pos' };
  }

  const durationMs = timestampsMs[count - 1] - timestampsMs[0];
  if (durationMs < 4000) {
    return { bpm: null, sqiScore: 0, sqiLabel: 'Collecting...', waveform: [], measuredFps: 0, algorithm: 'pos' };
  }

  const uniform = resampleUniformRgb(timestampsMs, r, g, b, new Array(count).fill(false), TARGET_FS);
  if (uniform.g.length < TARGET_FS * 4) {
    return {
      bpm: null,
      sqiScore: 0,
      sqiLabel: 'Collecting...',
      waveform: [],
      measuredFps: uniform.measuredFps,
      algorithm: 'pos'
    };
  }

  const rawStd = computeStd(uniform.g);
  if (rawStd < 0.005) {
    return {
      bpm: null,
      sqiScore: 0.15,
      sqiLabel: 'Low (Flat Signal)',
      waveform: new Array(Math.min(150, uniform.g.length)).fill(0),
      measuredFps: uniform.measuredFps,
      algorithm: 'pos'
    };
  }

  // Trim initial 0.4s exposure settle transient once >= 5.5s of uniform data exists
  const trim = uniform.g.length > 165 ? 12 : 0;
  const rSeg = trim ? uniform.r.subarray(trim) : uniform.r;
  const gSeg = trim ? uniform.g.subarray(trim) : uniform.g;
  const bSeg = trim ? uniform.b.subarray(trim) : uniform.b;

  const pos = extractPosBvp(rSeg, gSeg, bSeg, TARGET_FS, priorBpm);
  const chrom = extractChromBvp(rSeg, gSeg, bSeg, TARGET_FS, priorBpm);
  const green = extractGreenBvp(gSeg, TARGET_FS, priorBpm);

  const candidates = [
    { alg: 'pos', out: pos, bias: 1.3 },
    { alg: 'chrom', out: chrom, bias: 1.2 },
    { alg: 'green', out: green, bias: 0.7 }
  ]
    .filter((c) => c.out.spectral.bpm !== null && c.out.spectral.bpm >= 42 && c.out.spectral.bpm <= 190)
    .map((c) => ({
      alg: c.alg,
      bpm: c.out.spectral.bpm,
      sqi: c.out.spectral.sqi,
      signal: c.out.signal,
      weight: Math.pow(Math.max(1, c.out.spectral.sqi), 1.4) * c.bias
    }));

  const bestCandidate =
    candidates.length > 0
      ? candidates.reduce((best, cur) => (cur.sqi * cur.bias > best.sqi * best.bias ? cur : best), candidates[0])
      : { alg: 'pos', signal: pos.signal, sqi: pos.spectral.sqi, bpm: null };

  const waveform = Array.from(bestCandidate.signal.slice(-150));

  const reliable = candidates.filter((c) => c.sqi >= 18);
  if (reliable.length === 0 || (reliable.length === 1 && reliable[0].sqi < 25)) {
    const lowScore = Number(Math.max(0.15, Math.min(0.45, bestCandidate.sqi / 100)).toFixed(2));
    return {
      bpm: null,
      sqiScore: lowScore,
      sqiLabel: `Low (${lowScore}) — Weak Pulse Signal`,
      waveform,
      measuredFps: uniform.measuredFps,
      algorithm: bestCandidate.alg
    };
  }

  const consensusBpm = Math.round(weightedMedian(reliable));
  if (consensusBpm < 42 || consensusBpm > 190) {
    return {
      bpm: null,
      sqiScore: 0.28,
      sqiLabel: 'Low (Out of Physiological Band)',
      waveform,
      measuredFps: uniform.measuredFps,
      algorithm: bestCandidate.alg
    };
  }

  const posBpm = pos.spectral.bpm;
  const chromBpm = chrom.spectral.bpm;
  const posChromAgree =
    posBpm !== null && chromBpm !== null ? Math.abs(posBpm - chromBpm) <= 8 : false;

  // Map spectral SNR SQI (where webcam indoor SNR ~25..75) onto 0.20..0.95 confidence scale
  const peakSqi = Math.max(...reliable.map((c) => c.sqi));
  const agreementBonus = posChromAgree ? 0.14 : 0;
  const sqiScore = Number(
    Math.max(0.25, Math.min(0.95, 0.25 + (peakSqi / 100) * 0.68 + agreementBonus)).toFixed(2)
  );
  const sqiLabel =
    sqiScore >= 0.72
      ? `Good (${sqiScore})`
      : sqiScore >= 0.52
        ? `Moderate (${sqiScore})`
        : `Low (${sqiScore})`;

  return {
    bpm: consensusBpm,
    sqiScore,
    sqiLabel,
    waveform,
    measuredFps: Math.round(uniform.measuredFps * 10) / 10,
    algorithm: bestCandidate.alg
  };
}
