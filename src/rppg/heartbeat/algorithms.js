/**
 * Multi-Algorithm rPPG Signal Extractors:
 * POS (Wang et al. 2017), Bandpassed Sliding-Window CHROM (de Haan & Jeanne 2013),
 * OMIT (QR Subspace Orthogonal Projection, Casado & Lopez 2022),
 * LGI (Local Group Invariance, Pilz et al. 2018),
 * Bandpassed JADE ICA, Bandpassed PCA, and Green (EVM).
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

function clamp(val, min, max) {
  return Math.max(min, Math.min(max, val));
}

function makeHammingWeights(len) {
  const w = new Float64Array(len);
  if (len <= 1) {
    if (len === 1) w[0] = 1;
    return w;
  }
  const denom = len - 1;
  for (let i = 0; i < len; i += 1) {
    w[i] = 0.54 - 0.46 * Math.cos((2 * Math.PI * i) / denom);
  }
  return w;
}

/**
 * Normalizes weighted overlap-add accumulation so start/end boundary samples retain uniform gain.
 */
function normalizeWolaBuffer(acc, weightSum) {
  const n = acc.length;
  const out = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    out[i] = weightSum[i] > 1e-8 ? acc[i] / weightSum[i] : acc[i];
  }
  return out;
}

/**
 * Extracts bandpassed negative-green cardiac AC reference (positive at systole)
 * so all multi-ROI waveforms share consistent physiological polarity.
 */
function computeGreenAcReference(g, fs) {
  const n = g.length;
  const gMean = Math.max(1e-6, computeMean(g));
  const norm = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    norm[i] = 1 - g[i] / gMean;
  }
  const lambda = Math.max(16, Math.round(2.1 * fs));
  const detrended = smoothnessPriorsDetrend(norm, lambda);
  return bandpassZeroPhase(detrended, fs, 0.7, 3.5);
}

function alignPolarityWithGreenAc(bvp, greenAcRef) {
  const n = Math.min(bvp.length, greenAcRef.length);
  let dot = 0;
  for (let i = 0; i < n; i += 1) {
    dot += bvp[i] * greenAcRef[i];
  }
  if (dot < 0) {
    const flipped = new Float64Array(bvp.length);
    for (let i = 0; i < bvp.length; i += 1) flipped[i] = -bvp[i];
    return flipped;
  }
  return bvp;
}

function finalizeBvpSignal(algorithm, rawBvp, gRawOrNull, greenAcRef, fs, priorBpm) {
  const lambda = Math.max(16, Math.round(2.1 * fs));
  const detrended = smoothnessPriorsDetrend(rawBvp, lambda);
  const filtered = bandpassZeroPhase(detrended, fs, 0.7, 3.5);
  const ref = greenAcRef || (gRawOrNull ? computeGreenAcReference(gRawOrNull, fs) : null);
  const aligned = ref ? alignPolarityWithGreenAc(filtered, ref) : filtered;
  const signal = zScoreNormalize(aligned);
  const spectral = analyzeCardiacSpectrum(signal, fs, 4096, priorBpm);
  return { algorithm, signal, spectral };
}

function normalizeAndBandpassRgb(r, g, b, fs) {
  const n = r.length;
  const meanR = Math.max(1e-6, computeMean(r));
  const meanG = Math.max(1e-6, computeMean(g));
  const meanB = Math.max(1e-6, computeMean(b));

  const rn = new Float64Array(n);
  const gn = new Float64Array(n);
  const bn = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    rn[i] = r[i] / meanR - 1;
    gn[i] = g[i] / meanG - 1;
    bn[i] = b[i] / meanB - 1;
  }

  const lambda = Math.max(16, Math.round(2.1 * fs));
  return {
    rBand: bandpassZeroPhase(smoothnessPriorsDetrend(rn, lambda), fs, 0.7, 3.5),
    gBand: bandpassZeroPhase(smoothnessPriorsDetrend(gn, lambda), fs, 0.7, 3.5),
    bBand: bandpassZeroPhase(smoothnessPriorsDetrend(bn, lambda), fs, 0.7, 3.5)
  };
}

export function extractGreenBvp(g, fs, priorBpm = null) {
  const greenAc = computeGreenAcReference(g, fs);
  const smoothed = movingAverage(greenAc, 1, 1);
  const signal = zScoreNormalize(smoothed);
  const spectral = analyzeCardiacSpectrum(signal, fs, 4096, priorBpm);
  return { algorithm: 'green', signal, spectral };
}

export function extractPosBvp(r, g, b, fs, priorBpm = null) {
  const n = r.length;
  const { rBand, gBand, bBand } = normalizeAndBandpassRgb(r, g, b, fs);

  const acc = new Float64Array(n);
  const weightSum = new Float64Array(n);
  const winLen = Math.max(16, Math.min(n, Math.round(1.6 * fs)));
  const hamming = makeHammingWeights(winLen);

  const s1 = new Float64Array(winLen);
  const s2 = new Float64Array(winLen);

  for (let start = 0; start <= n - winLen; start += 1) {
    for (let k = 0; k < winLen; k += 1) {
      const idx = start + k;
      s1[k] = gBand[idx] - bBand[idx];
      s2[k] = gBand[idx] + bBand[idx] - 2 * rBand[idx];
    }

    const std1 = computeStd(s1);
    const std2 = computeStd(s2);
    const alpha = std2 > 1e-6 ? clamp(std1 / std2, 0.1, 3.0) : 0;

    let hMean = 0;
    for (let k = 0; k < winLen; k += 1) {
      hMean += s1[k] + alpha * s2[k];
    }
    hMean /= winLen;

    for (let k = 0; k < winLen; k += 1) {
      const w = hamming[k];
      acc[start + k] += (s1[k] + alpha * s2[k] - hMean) * w;
      weightSum[start + k] += w;
    }
  }

  return finalizeBvpSignal('pos', normalizeWolaBuffer(acc, weightSum), g, null, fs, priorBpm);
}

/**
 * Bandpassed Sliding-Window CHROM (de Haan & Jeanne, 2013):
 * Bandpasses normalized RGB channels before estimating chrominance ratio alpha = std(X)/std(Y)
 * so slow auto-white-balance and intensity drift do not distort the motion-cancellation gain.
 */
export function extractChromBvp(r, g, b, fs, priorBpm = null) {
  const n = r.length;
  const { rBand, gBand, bBand } = normalizeAndBandpassRgb(r, g, b, fs);

  const acc = new Float64Array(n);
  const weightSum = new Float64Array(n);
  const winLen = Math.max(16, Math.min(n, Math.round(1.6 * fs)));
  const hamming = makeHammingWeights(winLen);

  const xs = new Float64Array(winLen);
  const ys = new Float64Array(winLen);

  for (let start = 0; start <= n - winLen; start += 1) {
    for (let k = 0; k < winLen; k += 1) {
      const idx = start + k;
      xs[k] = 3 * rBand[idx] - 2 * gBand[idx];
      ys[k] = 1.5 * rBand[idx] + gBand[idx] - 1.5 * bBand[idx];
    }

    const stdX = computeStd(xs);
    const stdY = computeStd(ys);
    const alpha = stdY > 1e-6 ? clamp(stdX / stdY, 0.15, 2.5) : 1.0;

    let cMean = 0;
    for (let k = 0; k < winLen; k += 1) {
      cMean += xs[k] - alpha * ys[k];
    }
    cMean /= winLen;

    for (let k = 0; k < winLen; k += 1) {
      const w = hamming[k];
      acc[start + k] += (xs[k] - alpha * ys[k] - cMean) * w;
      weightSum[start + k] += w;
    }
  }

  return finalizeBvpSignal('chrom', normalizeWolaBuffer(acc, weightSum), g, null, fs, priorBpm);
}

/**
 * OMIT (Orthogonal Matrix Image Transformation, Casado & Lopez, 2022):
 * Builds a local QR Gram-Schmidt orthonormal basis spanning both the local skin
 * illumination vector and neutral specular axis [1, 1, 1], projecting bandpassed
 * RGB signals onto the 3rd orthogonal chrominance pulse basis vector.
 */
export function extractOmitBvp(r, g, b, fs, priorBpm = null) {
  const n = r.length;
  const { rBand, gBand, bBand } = normalizeAndBandpassRgb(r, g, b, fs);

  const acc = new Float64Array(n);
  const weightSum = new Float64Array(n);
  const winLen = Math.max(16, Math.min(n, Math.round(1.6 * fs)));
  const hamming = makeHammingWeights(winLen);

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

    const norm0 = Math.hypot(meanR, meanG, meanB);
    if (norm0 < 1e-4) continue;

    // QR q0 along skin reflection mean
    const e0x = meanR / norm0;
    const e0y = meanG / norm0;
    const e0z = meanB / norm0;

    // QR q1 orthogonalizing neutral white specular direction [1, 1, 1] against q0
    const invSqrt3 = 1 / Math.sqrt(3);
    const dotSpec = (e0x + e0y + e0z) * invSqrt3;
    let u1x = invSqrt3 - dotSpec * e0x;
    let u1y = invSqrt3 - dotSpec * e0y;
    let u1z = invSqrt3 - dotSpec * e0z;
    const norm1 = Math.hypot(u1x, u1y, u1z);

    let px, py, pz;
    if (norm1 > 1e-4) {
      const e1x = u1x / norm1;
      const e1y = u1y / norm1;
      const e1z = u1z / norm1;
      // q2 = q0 x q1: orthogonal to both intensity gain and additive neutral specular motion
      px = e0y * e1z - e0z * e1y;
      py = e0z * e1x - e0x * e1z;
      pz = e0x * e1y - e0y * e1x;
    } else {
      // Degenerate neutral-greyskin fallback: green-minus-red/blue chrominance plane
      px = -0.5;
      py = 1.0;
      pz = -0.5;
    }

    // Keep positive green projection polarity consistency before WOLA sum
    if (py < 0) {
      px = -px;
      py = -py;
      pz = -pz;
    }

    let wMean = 0;
    const tmp = new Float64Array(winLen);
    for (let k = 0; k < winLen; k += 1) {
      const idx = start + k;
      const val = px * rBand[idx] + py * gBand[idx] + pz * bBand[idx];
      tmp[k] = val;
      wMean += val;
    }
    wMean /= winLen;
    for (let k = 0; k < winLen; k += 1) {
      const w = hamming[k];
      acc[start + k] += (tmp[k] - wMean) * w;
      weightSum[start + k] += w;
    }
  }

  return finalizeBvpSignal('omit', normalizeWolaBuffer(acc, weightSum), g, null, fs, priorBpm);
}

/**
 * LGI (Local Group Invariance, Pilz et al., CVPRW 2018):
 * Maps each RGB frame onto the unit intensity sphere x(t)/||x(t)|| (exact scaling invariance),
 * applies local tangent projection P = I - u*u^T via local eigenvector u,
 * and projects onto balanced hemoglobin contrast [-0.5, 1.0, -0.5] orthogonalized against [1,1,1] & u.
 */
export function extractLgiBvp(r, g, b, fs, priorBpm = null) {
  const n = r.length;
  // Normalize every frame onto unit sphere x(t) / ||x(t)|| for instantaneous brightness-group invariance
  const sr = new Float64Array(n);
  const sg = new Float64Array(n);
  const sb = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    const norm = Math.hypot(r[i], g[i], b[i]);
    if (norm > 1e-6) {
      sr[i] = r[i] / norm;
      sg[i] = g[i] / norm;
      sb[i] = b[i] / norm;
    }
  }

  const lambda = Math.max(16, Math.round(2.1 * fs));
  const rBand = bandpassZeroPhase(smoothnessPriorsDetrend(sr, lambda), fs, 0.7, 3.5);
  const gBand = bandpassZeroPhase(smoothnessPriorsDetrend(sg, lambda), fs, 0.7, 3.5);
  const bBand = bandpassZeroPhase(smoothnessPriorsDetrend(sb, lambda), fs, 0.7, 3.5);

  const acc = new Float64Array(n);
  const weightSum = new Float64Array(n);
  const winLen = Math.max(16, Math.min(n, Math.round(1.6 * fs)));
  const hamming = makeHammingWeights(winLen);

  for (let start = 0; start <= n - winLen; start += 1) {
    const cov = new Float64Array(9);
    for (let k = 0; k < winLen; k += 1) {
      const rv = sr[start + k];
      const gv = sg[start + k];
      const bv = sb[start + k];
      cov[0] += rv * rv;
      cov[1] += rv * gv;
      cov[2] += rv * bv;
      cov[4] += gv * gv;
      cov[5] += gv * bv;
      cov[8] += bv * bv;
    }
    cov[3] = cov[1];
    cov[6] = cov[2];
    cov[7] = cov[5];

    const eig = eigenSymmetric3x3(cov);
    // Column 2 is dominant local skin direction u on the unit sphere
    const u0 = eig.vectors[2];
    const u1 = eig.vectors[5];
    const u2 = eig.vectors[8];

    // Hemoglobin contrast [-0.5, 1.0, -0.5] mapped onto tangent subspace P = I - u*u^T
    const dot = -0.5 * u0 + 1.0 * u1 - 0.5 * u2;
    let w0 = -0.5 - dot * u0;
    let w1 = 1.0 - dot * u1;
    let w2 = -0.5 - dot * u2;
    const wNorm = Math.hypot(w0, w1, w2);
    if (wNorm > 1e-6) {
      w0 /= wNorm;
      w1 /= wNorm;
      w2 /= wNorm;
    }
    if (w1 < 0) {
      w0 = -w0;
      w1 = -w1;
      w2 = -w2;
    }

    let wMean = 0;
    const tmp = new Float64Array(winLen);
    for (let k = 0; k < winLen; k += 1) {
      const idx = start + k;
      const val = w0 * rBand[idx] + w1 * gBand[idx] + w2 * bBand[idx];
      tmp[k] = val;
      wMean += val;
    }
    wMean /= winLen;
    for (let k = 0; k < winLen; k += 1) {
      const w = hamming[k];
      acc[start + k] += (tmp[k] - wMean) * w;
      weightSum[start + k] += w;
    }
  }

  return finalizeBvpSignal('lgi', normalizeWolaBuffer(acc, weightSum), g, null, fs, priorBpm);
}

function selectBestComponent(components, greenAcRef, fs, priorBpm) {
  let bestSignal = new Float64Array(components[0].length);
  let bestSpectral = {
    bpm: null,
    frequencyHz: null,
    sqi: -1,
    peakPower: 0,
    spectrum: [],
    cardiacPower: null,
    binHz: 0,
    minBin: 0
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

  const aligned = alignPolarityWithGreenAc(bestSignal, greenAcRef);
  return { signal: aligned, spectral: bestSpectral };
}

export function extractJadeIcaBvp(r, g, b, fs, priorBpm = null) {
  const { rBand, gBand, bBand } = normalizeAndBandpassRgb(r, g, b, fs);
  const rNorm = zScoreNormalize(rBand);
  const gNorm = zScoreNormalize(gBand);
  const bNorm = zScoreNormalize(bBand);

  const comps = jadeIca3(rNorm, gNorm, bNorm);
  const greenAc = computeGreenAcReference(g, fs);
  const best = selectBestComponent(comps, greenAc, fs, priorBpm);
  return { algorithm: 'jade_ica', signal: best.signal, spectral: best.spectral };
}

export function extractPcaBvp(r, g, b, fs, priorBpm = null) {
  const n = r.length;
  const { rBand, gBand, bBand } = normalizeAndBandpassRgb(r, g, b, fs);
  const rNorm = zScoreNormalize(rBand);
  const gNorm = zScoreNormalize(gBand);
  const bNorm = zScoreNormalize(bBand);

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

  const greenAc = computeGreenAcReference(g, fs);
  const best = selectBestComponent([pc0, pc1, pc2], greenAc, fs, priorBpm);
  return { algorithm: 'pca', signal: best.signal, spectral: best.spectral };
}
