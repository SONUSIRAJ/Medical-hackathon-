/**
 * 4096-pt Radix-2 Cooley-Tukey FFT, Hann windowing, parabolic peak interpolation,
 * anti-harmonic disambiguation, and spectral SNR Signal Quality Index (SQI).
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

export function analyzeCardiacSpectrum(signal, sampleRateHz, fftSize = 4096, priorBpm = null) {
  if (signal.length < 32 || sampleRateHz <= 0) {
    return { bpm: null, frequencyHz: null, sqi: 0, peakPower: 0, spectrum: [] };
  }

  const size = Math.max(fftSize, nextPow2(signal.length));
  const power = computePowerSpectrum(signal, size);
  const binHz = sampleRateHz / size;

  const minBin = Math.max(1, Math.floor(MIN_HZ / binHz));
  const maxBin = Math.min(power.length - 2, Math.ceil(MAX_HZ / binHz));

  if (maxBin <= minBin) {
    return { bpm: null, frequencyHz: null, sqi: 0, peakPower: 0, spectrum: [] };
  }

  let bestBin = minBin;
  let bestVal = -1;
  let totalPassbandPower = 0;

  for (let k = minBin; k <= maxBin; k += 1) {
    const p = power[k];
    totalPassbandPower += p;
    if (p > bestVal) {
      bestVal = p;
      bestBin = k;
    }
  }

  if (totalPassbandPower <= 1e-18 || bestVal <= 0) {
    return { bpm: null, frequencyHz: null, sqi: 0, peakPower: 0, spectrum: [] };
  }

  let selectedBin = bestBin;
  const bestHz = bestBin * binHz;

  const halfHz = bestHz * 0.5;
  if (halfHz >= MIN_HZ) {
    const halfBin = Math.round(halfHz / binHz);
    const searchLow = Math.max(minBin, halfBin - 3);
    const searchHigh = Math.min(maxBin, halfBin + 3);
    let subPeakBin = searchLow;
    let subPeakVal = -1;
    for (let k = searchLow; k <= searchHigh; k += 1) {
      if (power[k] > subPeakVal) {
        subPeakVal = power[k];
        subPeakBin = k;
      }
    }
    const subRatio = subPeakVal / bestVal;
    const alignsWithPrior =
      priorBpm !== null && Math.abs(subPeakBin * binHz * 60 - priorBpm) < 12;
    if (subRatio >= 0.45 || (alignsWithPrior && subRatio >= 0.28)) {
      selectedBin = subPeakBin;
    }
  }

  if (priorBpm !== null) {
    const priorHz = priorBpm / 60;
    const priorCenterBin = Math.round(priorHz / binHz);
    const nearLow = Math.max(minBin, priorCenterBin - Math.round(0.22 / binHz));
    const nearHigh = Math.min(maxBin, priorCenterBin + Math.round(0.22 / binHz));
    let localPeakBin = nearLow;
    let localPeakVal = -1;
    for (let k = nearLow; k <= nearHigh; k += 1) {
      if (power[k] > localPeakVal) {
        localPeakVal = power[k];
        localPeakBin = k;
      }
    }
    if (
      Math.abs(selectedBin - localPeakBin) * binHz * 60 > 18 &&
      localPeakVal >= bestVal * 0.72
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
      power: bestVal > 0 ? binMax / bestVal : 0
    });
  }

  return {
    bpm,
    frequencyHz,
    sqi,
    peakPower: power[selectedBin],
    spectrum
  };
}
