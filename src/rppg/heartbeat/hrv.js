/**
 * Heart Rate Variability (RMSSD, SDNN, mean IBI) estimation from filtered BVP waveform.
 * Uses Catmull-Rom cubic upsampling to 240 Hz before parabolic peak localization
 * to minimize quantization error on beat-to-beat interval differences.
 */

import { computeStd, upsampleCubicCatmullRom } from './filters.js';

const HRV_TARGET_FS = 240;

export function extractHrvMetrics(bvp, sampleRateHz, estimatedBpm) {
  if (bvp.length < sampleRateHz * 4 || sampleRateHz <= 0) {
    return { meanIbiMs: null, rmssdMs: null, sdnnMs: null };
  }

  const stdRaw = computeStd(bvp);
  if (stdRaw < 1e-6) {
    return { meanIbiMs: null, rmssdMs: null, sdnnMs: null };
  }

  const factor = sampleRateHz < HRV_TARGET_FS ? Math.max(1, Math.round(HRV_TARGET_FS / sampleRateHz)) : 1;
  const upsampled = factor > 1 ? upsampleCubicCatmullRom(bvp, factor) : bvp;
  const effFs = sampleRateHz * factor;
  const std = computeStd(upsampled);

  const expectedPeriodSec =
    estimatedBpm && estimatedBpm >= 40 && estimatedBpm <= 210 ? 60 / estimatedBpm : 0.85;
  const minPeakDistanceSamples = Math.max(
    Math.round(0.28 * effFs),
    Math.round(0.6 * expectedPeriodSec * effFs)
  );
  const minAmplitude = 0.25 * std;

  const peakTimesMs = [];
  let lastPeakIdx = -minPeakDistanceSamples;

  for (let i = 1; i < upsampled.length - 1; i += 1) {
    const curr = upsampled[i];
    if (curr > upsampled[i - 1] && curr >= upsampled[i + 1] && curr > minAmplitude) {
      const denom = upsampled[i - 1] - 2 * curr + upsampled[i + 1];
      const delta =
        Math.abs(denom) > 1e-12
          ? Math.max(-0.5, Math.min(0.5, 0.5 * ((upsampled[i - 1] - upsampled[i + 1]) / denom)))
          : 0;
      const peakMs = ((i + delta) * 1000) / effFs;

      if (i - lastPeakIdx >= minPeakDistanceSamples) {
        peakTimesMs.push(peakMs);
        lastPeakIdx = i;
      } else if (peakTimesMs.length > 0 && curr > upsampled[lastPeakIdx]) {
        peakTimesMs[peakTimesMs.length - 1] = peakMs;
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
  const cleanIbis = rawIbis.filter((ibi) => ibi >= 0.7 * medianIbi && ibi <= 1.35 * medianIbi);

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
