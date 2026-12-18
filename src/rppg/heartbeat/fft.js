/**
 * 4096-pt Radix-2 Cooley-Tukey FFT, Welch PSD blending, Hann windowing,
 * parabolic peak interpolation, harmonic comb disambiguation, and SNR SQI.
 */

export const MIN_BPM = 42;
export const MAX_BPM = 210;
export const MIN_HZ = MIN_BPM / 60; // 0.70 Hz
export const MAX_HZ = MAX_BPM / 60; // 3.50 Hz

export function nextPow2(n) {
  let p = 1;
  while (p < n) p <<= 1;
  return p;
}

export function hannWindow(n) {
  const w = new Float64Array(n);
  if (n <= 1) {
    if (n === 1) w[0] = 1;
    return w;
  }
  const denom = n - 1;
  for (let i = 0; i < n; i += 1) {
    w[i] = 0.5 * (1 - Math.cos((2 * Math.PI * i) / denom));
  }
  return w;
}

export function fftInPlace(re, im) {
  const n = re.length;
  if (n <= 1 || (n & (n - 1)) !== 0) {
    throw new Error(`FFT length must be a power of 2 > 1, got ${n}`);
  }

  for (let i = 1, j = 0; i < n; i += 1) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) {
      j ^= bit;
    }
    j ^= bit;
    if (i < j) {
      const tr = re[i];
      re[i] = re[j];
      re[j] = tr;
      const ti = im[i];
      im[i] = im[j];
      im[j] = ti;
    }
  }

  for (let len = 2; len <= n; len <<= 1) {
    const half = len >> 1;
    const angle = (-2 * Math.PI) / len;
    const wStepRe = Math.cos(angle);
    const wStepIm = Math.sin(angle);

    for (let start = 0; start < n; start += len) {
      let wRe = 1;
      let wIm = 0;
      for (let k = 0; k < half; k += 1) {
        const evenIdx = start + k;
        const oddIdx = evenIdx + half;
        const tRe = wRe * re[oddIdx] - wIm * im[oddIdx];
        const tIm = wRe * im[oddIdx] + wIm * re[oddIdx];

        re[oddIdx] = re[evenIdx] - tRe;
        im[oddIdx] = im[evenIdx] - tIm;
        re[evenIdx] += tRe;
        im[evenIdx] += tIm;

        const nextWRe = wRe * wStepRe - wIm * wStepIm;
        wIm = wRe * wStepIm + wIm * wStepRe;
        wRe = nextWRe;
      }
    }
  }
}

export function computePowerSpectrum(signal, fftSize = 4096) {
  const n = signal.length;
  const size = Math.max(fftSize, nextPow2(n));
  const re = new Float64Array(size);
  const im = new Float64Array(size);

  if (n === 0) return new Float64Array(size / 2 + 1);

  let mean = 0;
  for (let i = 0; i < n; i += 1) mean += signal[i];
  mean /= n;

  const win = hannWindow(n);
  let winPowerSum = 0;
  for (let i = 0; i < n; i += 1) {
    const v = (signal[i] - mean) * win[i];
    re[i] = v;
    winPowerSum += win[i] * win[i];
  }

  fftInPlace(re, im);

  const numBins = size / 2 + 1;
  const power = new Float64Array(numBins);
  const scale = winPowerSum > 1e-12 ? 1 / winPowerSum : 1;
  for (let k = 0; k < numBins; k += 1) {
    power[k] = (re[k] * re[k] + im[k] * im[k]) * scale;
  }
  return power;
}

/**
 * Welch-blended PSD: combines full-window periodogram (high Rayleigh resolution)
 * with 50%-overlapping 6s sub-window averaged PSD on longer buffers (>=8.5s)
 * to suppress noise variance without broadening spectral peaks.
 */
export function computeWelchPowerSpectrum(signal, sampleRateHz, fftSize = 4096) {
  const size = Math.max(fftSize, nextPow2(signal.length));
  const fullPower = computePowerSpectrum(signal, size);
  const segLen = Math.round(sampleRateHz * 6.0);

  if (signal.length < segLen + Math.round(sampleRateHz * 2.5)) {
    return fullPower;
  }

  const hop = Math.max(16, Math.floor(segLen * 0.5));
  const welch = new Float64Array(fullPower.length);
  let segCount = 0;

  for (let start = 0; start + segLen <= signal.length; start += hop) {
    const segPower = computePowerSpectrum(signal.subarray(start, start + segLen), size);
    for (let k = 0; k < welch.length; k += 1) {
      welch[k] += segPower[k];
    }
    segCount += 1;
  }

  if (segCount <= 1) return fullPower;
  const out = new Float64Array(fullPower.length);
  for (let k = 0; k < out.length; k += 1) {
    out[k] = 0.72 * fullPower[k] + 0.28 * (welch[k] / segCount);
  }
  return out;
}

function parabolicPeakBin(power, k) {
  if (k <= 0 || k >= power.length - 1) return k;
  const left = power[k - 1];
  const center = power[k];
  const right = power[k + 1];
  const denom = left - 2 * center + right;
  if (Math.abs(denom) < 1e-18) return k;
  const delta = 0.5 * ((left - right) / denom);
  return k + Math.max(-0.5, Math.min(0.5, delta));
}

function scorePowerSpectrum(power, sampleRateHz, size, priorBpm = null) {
  const binHz = sampleRateHz / size;
  const minBin = Math.max(1, Math.floor(MIN_HZ / binHz));
  const maxBin = Math.min(power.length - 2, Math.ceil(MAX_HZ / binHz));

  if (maxBin <= minBin) {
    return {
      bpm: null,
      frequencyHz: null,
      sqi: 0,
      peakPower: 0,
      spectrum: [],
      cardiacPower: null,
      binHz,
      minBin
    };
  }

  let bestRawVal = -1;
  let totalPassbandPower = 0;
  for (let k = minBin; k <= maxBin; k += 1) {
    const p = power[k];
    totalPassbandPower += p;
    if (p > bestRawVal) bestRawVal = p;
  }

  if (totalPassbandPower <= 1e-18 || bestRawVal <= 0) {
    return {
      bpm: null,
      frequencyHz: null,
      sqi: 0,
      peakPower: 0,
      spectrum: [],
      cardiacPower: null,
      binHz,
      minBin
    };
  }

  // Harmonic comb scoring: only grant 2nd-harmonic confirmation for genuine fundamentals >= 54 BPM
  // (prevents weak 42-54 BPM respiratory/postural drift from stealing power from 84-108 BPM peaks).
  let selectedBin = minBin;
  let bestCombScore = -Infinity;
  for (let k = minBin; k <= maxBin; k += 1) {
    const p = power[k];
    const freqHz = k * binHz;
    const twoK = k * 2;
    const secondHarmonic =
      freqHz >= 0.9 && twoK <= maxBin && p >= power[twoK] * 0.85 ? power[twoK] : 0;
    const combScore = p + 0.18 * secondHarmonic;
    if (combScore > bestCombScore) {
      bestCombScore = combScore;
      selectedBin = k;
    }
  }

  // Prevent locking onto 2x harmonic (>108 BPM) when a genuine resting fundamental exists at f/2
  if (selectedBin * binHz > 1.8) {
    const halfCenter = Math.round(selectedBin * 0.5);
    const searchRad = Math.max(1, Math.round(0.08 / binHz));
    let halfBestBin = halfCenter;
    let halfBestVal = -1;
    for (
      let k = Math.max(minBin, halfCenter - searchRad);
      k <= Math.min(maxBin, halfCenter + searchRad);
      k += 1
    ) {
      if (power[k] > halfBestVal) {
        halfBestVal = power[k];
        halfBestBin = k;
      }
    }
    const halfHz = halfBestBin * binHz;
    if (halfHz >= 0.8 && halfHz <= 1.65 && halfBestVal >= power[selectedBin] * 0.48) {
      selectedBin = halfBestBin;
    }
  }

  // Track-consistent local refinement when priorBpm is supplied (suppress +/-8..25 BPM jumps)
  if (priorBpm !== null) {
    const priorHz = priorBpm / 60;
    const priorCenterBin = Math.round(priorHz / binHz);
    const nearLow = Math.max(minBin, priorCenterBin - Math.round(0.18 / binHz));
    const nearHigh = Math.min(maxBin, priorCenterBin + Math.round(0.18 / binHz));
    let localPeakBin = nearLow;
    let localPeakVal = -1;
    for (let k = nearLow; k <= nearHigh; k += 1) {
      if (power[k] > localPeakVal) {
        localPeakVal = power[k];
        localPeakBin = k;
      }
    }
    if (
      Math.abs(selectedBin - localPeakBin) * binHz * 60 > 8 &&
      localPeakVal >= power[selectedBin] * 0.84
    ) {
      selectedBin = localPeakBin;
    }
  }

  const refinedBin = parabolicPeakBin(power, selectedBin);
  const frequencyHz = refinedBin * binHz;
  const bpm = frequencyHz * 60;

  const halfWidthBins = Math.max(2, Math.round(0.16 / binHz));
  let signalPower = 0;
  for (
    let k = Math.max(minBin, selectedBin - halfWidthBins);
    k <= Math.min(maxBin, selectedBin + halfWidthBins);
    k += 1
  ) {
    signalPower += power[k];
  }

  const harmonicBin = Math.round((frequencyHz * 2) / binHz);
  let harmonicPower = 0;
  if (harmonicBin >= minBin && harmonicBin <= maxBin) {
    for (
      let k = Math.max(minBin, harmonicBin - halfWidthBins);
      k <= Math.min(maxBin, harmonicBin + halfWidthBins);
      k += 1
    ) {
      harmonicPower += power[k];
    }
  }

  const noisePower = Math.max(1e-18, totalPassbandPower - signalPower - harmonicPower);
  const snrRatio = (signalPower + 0.25 * harmonicPower) / noisePower;
  const sqi = Math.max(0, Math.min(100, (100 * snrRatio) / (snrRatio + 1.65)));

  const spectrum = [];
  for (let b = MIN_BPM; b <= MAX_BPM; b += 2) {
    const centerHz = b / 60;
    const lowB = Math.max(minBin, Math.floor((centerHz - 1 / 60) / binHz));
    const highB = Math.min(maxBin, Math.ceil((centerHz + 1 / 60) / binHz));
    let binMax = 0;
    for (let k = lowB; k <= highB; k += 1) {
      if (power[k] > binMax) binMax = power[k];
    }
    spectrum.push({
      bpm: b,
      power: bestRawVal > 0 ? binMax / bestRawVal : 0
    });
  }

  const cardiacPower = new Float64Array(maxBin - minBin + 1);
  for (let k = minBin; k <= maxBin; k += 1) {
    cardiacPower[k - minBin] = power[k] / totalPassbandPower;
  }

  return {
    bpm,
    frequencyHz,
    sqi,
    peakPower: power[selectedBin],
    spectrum,
    cardiacPower,
    binHz,
    minBin
  };
}

export function analyzeCardiacSpectrum(signal, sampleRateHz, fftSize = 4096, priorBpm = null) {
  if (signal.length < 32 || sampleRateHz <= 0) {
    return {
      bpm: null,
      frequencyHz: null,
      sqi: 0,
      peakPower: 0,
      spectrum: [],
      cardiacPower: null,
      binHz: 0,
      minBin: 0
    };
  }

  const size = Math.max(fftSize, nextPow2(signal.length));
  const power = computeWelchPowerSpectrum(signal, sampleRateHz, size);
  return scorePowerSpectrum(power, sampleRateHz, size, priorBpm);
}

/**
 * Multi-method normalized PSD consensus: averages SQI-weighted cardiac PSD slices
 * across clean chrominance/neural extractors before peak picking to suppress per-method spikes.
 */
export function fuseCardiacSpectra(weightedSpectrals, sampleRateHz, fftSize = 4096, priorBpm = null) {
  const valid = weightedSpectrals.filter(
    (entry) => entry?.spectral?.cardiacPower && entry.weight > 0 && entry.spectral.binHz > 0
  );
  if (valid.length === 0) return null;

  const ref = valid[0].spectral;
  const { minBin, binHz } = ref;
  const len = ref.cardiacPower.length;
  const fullLen = Math.max(minBin + len + 2, Math.floor(fftSize / 2) + 1);
  const fullPower = new Float64Array(fullLen);

  let wSum = 0;
  for (const entry of valid) {
    if (entry.spectral.cardiacPower.length !== len || entry.spectral.minBin !== minBin) continue;
    wSum += entry.weight;
    for (let i = 0; i < len; i += 1) {
      fullPower[minBin + i] += entry.spectral.cardiacPower[i] * entry.weight;
    }
  }
  if (wSum <= 0) return null;
  for (let i = 0; i < len; i += 1) {
    fullPower[minBin + i] /= wSum;
  }

  return scorePowerSpectrum(fullPower, sampleRateHz, Math.round(sampleRateHz / binHz), priorBpm);
}
