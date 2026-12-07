/**
 * Heart Rate Variability (RMSSD, SDNN, mean IBI) estimation from filtered BVP waveform.
 */

import { computeStd } from './filters.js';

export function extractHrvMetrics(bvp, sampleRateHz, estimatedBpm) {
  if (bvp.length < sampleRateHz * 4 || sampleRateHz <= 0) {
    return { meanIbiMs: null, rmssdMs: null, sdnnMs: null };
  }

  const std = computeStd(bvp);
  if (std < 1e-6) {
    return { meanIbiMs: null, rmssdMs: null, sdnnMs: null };
  }

  const expectedPeriodSec =
    estimatedBpm && estimatedBpm >= 40 && estimatedBpm <= 210 ? 60 / estimatedBpm : 0.85;
  const minPeakDistanceSamples = Math.max(
    Math.round(0.26 * sampleRateHz),
    Math.round(0.58 * expectedPeriodSec * sampleRateHz)
  );
  const minAmplitude = 0.25 * std;

  const peakTimesMs = [];
  let lastPeakIdx = -minPeakDistanceSamples;

  for (let i = 1; i < bvp.length - 1; i += 1) {
    const curr = bvp[i];
    if (curr > bvp[i - 1] && curr >= bvp[i + 1] && curr > minAmplitude) {
      if (i - lastPeakIdx >= minPeakDistanceSamples) {
        const denom = bvp[i - 1] - 2 * curr + bvp[i + 1];
        const delta =
          Math.abs(denom) > 1e-12
            ? Math.max(-0.5, Math.min(0.5, 0.5 * ((bvp[i - 1] - bvp[i + 1]) / denom)))
            : 0;
        peakTimesMs.push(((i + delta) * 1000) / sampleRateHz);
        lastPeakIdx = i;
      } else if (peakTimesMs.length > 0 && curr > bvp[lastPeakIdx]) {
        const denom = bvp[i - 1] - 2 * curr + bvp[i + 1];
        const delta =
          Math.abs(denom) > 1e-12
            ? Math.max(-0.5, Math.min(0.5, 0.5 * ((bvp[i - 1] - bvp[i + 1]) / denom)))
            : 0;
        peakTimesMs[peakTimesMs.length - 1] = ((i + delta) * 1000) / sampleRateHz;
        lastPeakIdx = i;
      }
    }
  }

  if (peakTimesMs.length < 5) {
    return { meanIbiMs: null, rmssdMs: null, sdnnMs: null };
  }

  const rawIbis = [];
  for (let i = 1; i < peakTimesMs.length; i += 1) {
    const ibi = peakTimesMs[i] - peakTimesMs[i - 1];
    if (ibi >= 285 && ibi <= 1500) rawIbis.push(ibi);
  }

  if (rawIbis.length < 4) {
    return { meanIbiMs: null, rmssdMs: null, sdnnMs: null };
  }

  const sorted = [...rawIbis].sort((a, b) => a - b);
  const medianIbi = sorted[Math.floor(sorted.length / 2)];
  const cleanIbis = rawIbis.filter((ibi) => ibi >= 0.68 * medianIbi && ibi <= 1.38 * medianIbi);

  if (cleanIbis.length < 4) {
    return { meanIbiMs: null, rmssdMs: null, sdnnMs: null };
  }

  let meanIbi = 0;
  for (const ibi of cleanIbis) meanIbi += ibi;
  meanIbi /= cleanIbis.length;

  let varSum = 0;
  for (const ibi of cleanIbis) {
    const d = ibi - meanIbi;
    varSum += d * d;
  }
  const sdnnMs = Math.sqrt(varSum / cleanIbis.length);

  let diffSqSum = 0;
  for (let i = 1; i < cleanIbis.length; i += 1) {
    const diff = cleanIbis[i] - cleanIbis[i - 1];
    diffSqSum += diff * diff;
  }
  const rmssdMs = Math.sqrt(diffSqSum / (cleanIbis.length - 1));

  return {
    meanIbiMs: Math.round(meanIbi),
    rmssdMs: Math.round(rmssdMs),
    sdnnMs: Math.round(sdnnMs)
  };
}
