/**
 * SUB ROSA — Innovation 02: Isolated rPPG Signal Processor
 * Strictly independent from Innovation 01 document/AI workflows.
 * Processes forehead/cheek ROI RGB averages (or synthetic test waveforms)
 * to compute a filtered pulse signal, SQI score, and BPM estimate.
 */

export function extractForeheadRoiGreenAndLuma(ctx, width, height) {
  const rx = Math.floor(width * 0.38);
  const ry = Math.floor(height * 0.2);
  const rw = Math.max(8, Math.floor(width * 0.24));
  const rh = Math.max(8, Math.floor(height * 0.12));

  const frame = ctx.getImageData(rx, ry, rw, rh).data;
  let sumG = 0;
  let sumLuma = 0;
  let count = 0;

  for (let i = 0; i < frame.length; i += 16) {
    const r = frame[i];
    const g = frame[i + 1];
    const b = frame[i + 2];
    sumG += g;
    sumLuma += 0.299 * r + 0.587 * g + 0.114 * b;
    count += 1;
  }

  return {
    greenMean: count ? sumG / count : 0,
    lumaMean: count ? sumLuma / count : 0
  };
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
