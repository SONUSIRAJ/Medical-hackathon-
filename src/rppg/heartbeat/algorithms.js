/**
 * Multi-Algorithm rPPG Signal Extractors:
 * POS (Wang et al. 2017), CHROM (de Haan & Jeanne 2013 / heartbeat xminay),
 * JADE ICA, PCA, and Green (EVM).
 */

import { analyzeCardiacSpectrum } from './fft.js';
import {
  bandpassZeroPhase,
  computeMean,
  computeStd,
  movingAverage,
  smoothnessPriorsDetrend,
  zScoreNormalize
} from './filters.js';
import { eigenSymmetric3x3, jadeIca3 } from './jade.js';

function alignPolarityWithGreen(bvp, greenRef) {
  const n = Math.min(bvp.length, greenRef.length);
  let dot = 0;
  for (let i = 0; i < n; i += 1) {
    dot += bvp[i] * -greenRef[i];
  }
  if (dot < 0) {
    const flipped = new Float64Array(bvp.length);
    for (let i = 0; i < bvp.length; i += 1) flipped[i] = -bvp[i];
    return flipped;
  }
  return bvp;
}

export function extractGreenBvp(g, fs, priorBpm = null) {
  const n = g.length;
  const gMean = Math.max(1e-6, computeMean(g));
  const norm = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    norm[i] = 1 - g[i] / gMean;
  }
  const lambda = Math.max(16, Math.round(2.1 * fs));
  const detrended = smoothnessPriorsDetrend(norm, lambda);
  const filtered = bandpassZeroPhase(detrended, fs, 0.7, 3.5);
  const smoothed = movingAverage(filtered, 1, 1);
  const signal = zScoreNormalize(smoothed);
  const spectral = analyzeCardiacSpectrum(signal, fs, 4096, priorBpm);
  return { algorithm: 'green', signal, spectral };
}

export function extractPosBvp(r, g, b, fs, priorBpm = null) {
  const n = r.length;
  const H = new Float64Array(n);
  const winLen = Math.max(16, Math.min(n, Math.round(1.6 * fs)));

  const s1 = new Float64Array(winLen);
  const s2 = new Float64Array(winLen);

  for (let start = 0; start <= n - winLen; start += 1) {
    let meanR = 0;
    let meanG = 0;
    let meanB = 0;
    for (let k = 0; k < winLen; k += 1) {
      meanR += r[start + k];
      meanG += g[start + k];
      meanB += b[start + k];
    }
    meanR /= winLen;
    meanG /= winLen;
    meanB /= winLen;

    if (meanR < 1e-4 || meanG < 1e-4 || meanB < 1e-4) continue;

    for (let k = 0; k < winLen; k += 1) {
      const rn = r[start + k] / meanR - 1;
      const gn = g[start + k] / meanG - 1;
      const bn = b[start + k] / meanB - 1;
      s1[k] = gn - bn;
      s2[k] = gn + bn - 2 * rn;
    }

    const std1 = computeStd(s1);
    const std2 = computeStd(s2);
    const alpha = std2 > 1e-8 ? std1 / std2 : 0;

    let hMean = 0;
    for (let k = 0; k < winLen; k += 1) {
      hMean += s1[k] + alpha * s2[k];
    }
    hMean /= winLen;

    for (let k = 0; k < winLen; k += 1) {
      H[start + k] += s1[k] + alpha * s2[k] - hMean;
    }
  }

  const lambda = Math.max(16, Math.round(2.1 * fs));
  const detrended = smoothnessPriorsDetrend(H, lambda);
  const filtered = bandpassZeroPhase(detrended, fs, 0.7, 3.5);
  const aligned = alignPolarityWithGreen(filtered, g);
  const signal = zScoreNormalize(aligned);
  const spectral = analyzeCardiacSpectrum(signal, fs, 4096, priorBpm);
  return { algorithm: 'pos', signal, spectral };
}

export function extractChromBvp(r, g, b, fs, priorBpm = null) {
  const n = r.length;
  const rMean = Math.max(1e-6, computeMean(r));
  const gMean = Math.max(1e-6, computeMean(g));
  const bMean = Math.max(1e-6, computeMean(b));

  const xs = new Float64Array(n);
  const ys = new Float64Array(n);

  for (let i = 0; i < n; i += 1) {
    const rn = r[i] / rMean - 1;
    const gn = g[i] / gMean - 1;
    const bn = b[i] / bMean - 1;
    xs[i] = 3 * rn - 2 * gn;
    ys[i] = 1.5 * rn + gn - 1.5 * bn;
  }

  const xf = bandpassZeroPhase(xs, fs, 0.7, 3.5);
  const yf = bandpassZeroPhase(ys, fs, 0.7, 3.5);

  const stdX = computeStd(xf);
  const stdY = computeStd(yf);
  const alpha = stdY > 1e-8 ? stdX / stdY : 0;

  const chrom = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    chrom[i] = xf[i] - alpha * yf[i];
  }

  const aligned = alignPolarityWithGreen(chrom, g);
  const signal = zScoreNormalize(aligned);
  const spectral = analyzeCardiacSpectrum(signal, fs, 4096, priorBpm);
  return { algorithm: 'chrom', signal, spectral };
}

function selectBestComponent(components, greenRef, fs, priorBpm) {
  let bestSignal = new Float64Array(components[0].length);
  let bestSpectral = {
    bpm: null,
    frequencyHz: null,
    sqi: -1,
    peakPower: 0,
    spectrum: []
  };

  for (const comp of components) {
    const filtered = bandpassZeroPhase(comp, fs, 0.7, 3.5);
    const normed = zScoreNormalize(filtered);
    const spectral = analyzeCardiacSpectrum(normed, fs, 4096, priorBpm);
    if (spectral.sqi > bestSpectral.sqi) {
      bestSpectral = spectral;
      bestSignal = normed;
    }
  }

  const aligned = alignPolarityWithGreen(bestSignal, greenRef);
  return { signal: aligned, spectral: bestSpectral };
}

export function extractJadeIcaBvp(r, g, b, fs, priorBpm = null) {
  const lambda = Math.max(16, Math.round(2.1 * fs));
  const rNorm = zScoreNormalize(smoothnessPriorsDetrend(r, lambda));
  const gNorm = zScoreNormalize(smoothnessPriorsDetrend(g, lambda));
  const bNorm = zScoreNormalize(smoothnessPriorsDetrend(b, lambda));

  const comps = jadeIca3(rNorm, gNorm, bNorm);
  const best = selectBestComponent(comps, gNorm, fs, priorBpm);
  return { algorithm: 'jade_ica', signal: best.signal, spectral: best.spectral };
}

export function extractPcaBvp(r, g, b, fs, priorBpm = null) {
  const n = r.length;
  const lambda = Math.max(16, Math.round(2.1 * fs));
  const rNorm = zScoreNormalize(smoothnessPriorsDetrend(r, lambda));
  const gNorm = zScoreNormalize(smoothnessPriorsDetrend(g, lambda));
  const bNorm = zScoreNormalize(smoothnessPriorsDetrend(b, lambda));

  const channels = [rNorm, gNorm, bNorm];
  const cov = new Float64Array(9);
  for (let i = 0; i < 3; i += 1) {
    for (let j = i; j < 3; j += 1) {
      let s = 0;
      for (let t = 0; t < n; t += 1) s += channels[i][t] * channels[j][t];
      cov[i * 3 + j] = s / Math.max(1, n);
      cov[j * 3 + i] = cov[i * 3 + j];
    }
  }

  const eig = eigenSymmetric3x3(cov);
  const pc0 = new Float64Array(n);
  const pc1 = new Float64Array(n);
  const pc2 = new Float64Array(n);

  for (let t = 0; t < n; t += 1) {
    pc0[t] = eig.vectors[0] * rNorm[t] + eig.vectors[3] * gNorm[t] + eig.vectors[6] * bNorm[t];
    pc1[t] = eig.vectors[1] * rNorm[t] + eig.vectors[4] * gNorm[t] + eig.vectors[7] * bNorm[t];
    pc2[t] = eig.vectors[2] * rNorm[t] + eig.vectors[5] * gNorm[t] + eig.vectors[8] * bNorm[t];
  }

  const best = selectBestComponent([pc0, pc1, pc2], gNorm, fs, priorBpm);
  return { algorithm: 'pca', signal: best.signal, spectral: best.spectral };
}
