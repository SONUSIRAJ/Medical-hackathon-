/**
 * Signal conditioning filters ported from heartbeat-master (opencv.cpp)
 * plus variable-FPS resampling and zero-phase Butterworth bandpass filtering.
 */

export function computeMeasuredFps(timestampsMs) {
  if (!timestampsMs || timestampsMs.length < 2) return 30;
  const spanSec = (timestampsMs[timestampsMs.length - 1] - timestampsMs[0]) / 1000;
  if (spanSec <= 1e-6) return 30;
  return (timestampsMs.length - 1) / spanSec;
}

/**
 * Resamples irregularly timed camera RGB samples onto a uniform grid at targetFs (30 Hz).
 */
export function resampleUniformRgb(timestampsMs, rVals, gVals, bVals, rescanFlags, targetFs = 30) {
  const n = timestampsMs.length;
  if (n < 2) {
    return {
      timestampsMs: new Float64Array(timestampsMs),
      r: new Float64Array(rVals),
      g: new Float64Array(gVals),
      b: new Float64Array(bVals),
      rescanJumps: [...rescanFlags],
      measuredFps: targetFs,
      targetFs
    };
  }

  const tStart = timestampsMs[0];
  const tEnd = timestampsMs[n - 1];
  const durationMs = tEnd - tStart;
  const measuredFps = computeMeasuredFps(timestampsMs);
  const dtMs = 1000 / targetFs;
  const outLen = Math.max(2, Math.floor(durationMs / dtMs) + 1);

  const outT = new Float64Array(outLen);
  const outR = new Float64Array(outLen);
  const outG = new Float64Array(outLen);
  const outB = new Float64Array(outLen);
  const outJumps = new Array(outLen).fill(false);

  const useKernelDownsample = measuredFps > targetFs * 1.35;
  let srcIdx = 0;
  for (let i = 0; i < outLen; i += 1) {
    const t = tStart + i * dtMs;
    outT[i] = t;

    while (srcIdx < n - 2 && timestampsMs[srcIdx + 1] < t) {
      srcIdx += 1;
    }

    if (useKernelDownsample) {
      // Triangular kernel anti-aliased downsampling across nearby frames (e.g. 60 Hz -> 30 Hz)
      const halfSpan = dtMs;
      let left = srcIdx;
      while (left > 0 && t - timestampsMs[left - 1] < halfSpan) left -= 1;
      let wSum = 0;
      let rSum = 0;
      let gSum = 0;
      let bSum = 0;
      let anyJump = false;
      for (let j = left; j < n && timestampsMs[j] - t < halfSpan; j += 1) {
        const w = Math.max(0.05, 1 - Math.abs(timestampsMs[j] - t) / halfSpan);
        wSum += w;
        rSum += rVals[j] * w;
        gSum += gVals[j] * w;
        bSum += bVals[j] * w;
        if (rescanFlags[j]) anyJump = true;
      }
      if (wSum > 0) {
        outR[i] = rSum / wSum;
        outG[i] = gSum / wSum;
        outB[i] = bSum / wSum;
        outJumps[i] = anyJump;
        continue;
      }
    }

    const t0 = timestampsMs[srcIdx];
    const t1 = timestampsMs[srcIdx + 1];
    const span = t1 - t0;
    const alpha = span > 1e-6 ? Math.max(0, Math.min(1, (t - t0) / span)) : 0;

    outR[i] = rVals[srcIdx] + alpha * (rVals[srcIdx + 1] - rVals[srcIdx]);
    outG[i] = gVals[srcIdx] + alpha * (gVals[srcIdx + 1] - gVals[srcIdx]);
    outB[i] = bVals[srcIdx] + alpha * (bVals[srcIdx + 1] - bVals[srcIdx]);
    if (rescanFlags[srcIdx] || rescanFlags[srcIdx + 1]) {
      outJumps[i] = true;
    }
  }

  return {
    timestampsMs: outT,
    r: outR,
    g: outG,
    b: outB,
    rescanJumps: outJumps,
    measuredFps,
    targetFs
  };
}

/**
 * Eliminates sudden DC step jumps caused by face re-detection, blinks, or exposure shifts
 * (from heartbeat-master opencv.cpp `denoise`), in O(N) with optional abrupt step detection.
 */
export function denoiseStepJumps(signal, jumps, maxRelStep = 0.032) {
  const n = signal.length;
  const out = new Float64Array(signal);
  if (n < 2) return out;

  const limit = jumps ? jumps.length : 0;
  let offset = 0;
  for (let i = 1; i < n; i += 1) {
    const prevAdj = out[i - 1];
    const currAdj = out[i] - offset;
    const isFlagged = i < limit && jumps[i];
    const relStep = Math.abs(prevAdj) > 8 ? Math.abs(currAdj - prevAdj) / Math.abs(prevAdj) : 0;
    if (isFlagged || relStep > maxRelStep) {
      offset += currAdj - prevAdj;
    }
    out[i] -= offset;
  }
  return out;
}

/**
 * Smoothness-priors detrending filter (Tarvainen et al., 2002), exact equivalent of
 * heartbeat-master opencv.cpp `detrend`: b = (I - (I + lambda^2 * D2^T * D2)^-1) * a.
 * Solved in O(N) via symmetric pentadiagonal LDL^T factorization.
 */
export function smoothnessPriorsDetrend(signal, lambda = 10) {
  const n = signal.length;
  if (n < 4 || lambda <= 0) {
    const copy = new Float64Array(signal);
    const mean = computeMean(copy);
    for (let i = 0; i < n; i += 1) copy[i] -= mean;
    return copy;
  }

  const reg = lambda * lambda;
  const d0 = new Float64Array(n);
  const d1 = new Float64Array(n);
  const d2 = new Float64Array(n);

  for (let i = 0; i < n; i += 1) d0[i] = 1;

  for (let k = 0; k < n - 2; k += 1) {
    d0[k] += reg * 1;
    d0[k + 1] += reg * 4;
    d0[k + 2] += reg * 1;
    d1[k] += reg * -2;
    d1[k + 1] += reg * -2;
    d2[k] += reg * 1;
  }

  const L1 = new Float64Array(n);
  const L2 = new Float64Array(n);
  const D = new Float64Array(n);

  for (let i = 0; i < n; i += 1) {
    let sum = d0[i];
    if (i >= 1) sum -= L1[i - 1] * L1[i - 1] * D[i - 1];
    if (i >= 2) sum -= L2[i - 2] * L2[i - 2] * D[i - 2];
    D[i] = sum;

    if (i + 1 < n) {
      let s1 = d1[i];
      if (i >= 1) s1 -= L1[i - 1] * L2[i - 1] * D[i - 1];
      L1[i] = s1 / D[i];
    }
    if (i + 2 < n) {
      L2[i] = d2[i] / D[i];
    }
  }

  const y = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    let val = signal[i];
    if (i >= 1) val -= L1[i - 1] * y[i - 1];
    if (i >= 2) val -= L2[i - 2] * y[i - 2];
    y[i] = val;
  }

  for (let i = 0; i < n; i += 1) y[i] /= D[i];

  const trend = new Float64Array(n);
  for (let i = n - 1; i >= 0; i -= 1) {
    let val = y[i];
    if (i + 1 < n) val -= L1[i] * trend[i + 1];
    if (i + 2 < n) val -= L2[i] * trend[i + 2];
    trend[i] = val;
  }

  const out = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    out[i] = signal[i] - trend[i];
  }
  return out;
}

function designButterworthLowpassBiquad(cutoffHz, sampleRateHz) {
  const omega = Math.tan((Math.PI * cutoffHz) / sampleRateHz);
  const k = Math.SQRT2 * omega;
  const omega2 = omega * omega;
  const norm = 1 / (1 + k + omega2);
  return {
    b0: omega2 * norm,
    b1: 2 * omega2 * norm,
    b2: omega2 * norm,
    a1: 2 * (omega2 - 1) * norm,
    a2: (1 - k + omega2) * norm
  };
}

function designButterworthHighpassBiquad(cutoffHz, sampleRateHz) {
  const omega = Math.tan((Math.PI * cutoffHz) / sampleRateHz);
  const k = Math.SQRT2 * omega;
  const omega2 = omega * omega;
  const norm = 1 / (1 + k + omega2);
  return {
    b0: norm,
    b1: -2 * norm,
    b2: norm,
    a1: 2 * (omega2 - 1) * norm,
    a2: (1 - k + omega2) * norm
  };
}

function applyBiquadForward(input, c) {
  const n = input.length;
  const out = new Float64Array(n);
  let x1 = input[0];
  let x2 = input[0];
  const dcGain = (c.b0 + c.b1 + c.b2) / (1 + c.a1 + c.a2);
  let y1 = input[0] * dcGain;
  let y2 = y1;

  for (let i = 0; i < n; i += 1) {
    const x0 = input[i];
    const y0 = c.b0 * x0 + c.b1 * x1 + c.b2 * x2 - c.a1 * y1 - c.a2 * y2;
    out[i] = y0;
    x2 = x1;
    x1 = x0;
    y2 = y1;
    y1 = y0;
  }
  return out;
}

function filtfiltBiquad(signal, coeffs) {
  const n = signal.length;
  if (n < 8) return new Float64Array(signal);

  const pad = Math.min(n - 1, 36);
  const paddedLen = n + 2 * pad;
  const padded = new Float64Array(paddedLen);

  for (let i = 0; i < pad; i += 1) {
    padded[i] = 2 * signal[0] - signal[pad - i];
  }
  for (let i = 0; i < n; i += 1) {
    padded[pad + i] = signal[i];
  }
  for (let i = 0; i < pad; i += 1) {
    padded[pad + n + i] = 2 * signal[n - 1] - signal[n - 2 - i];
  }

  const fwd = applyBiquadForward(padded, coeffs);
  const revIn = new Float64Array(paddedLen);
  for (let i = 0; i < paddedLen; i += 1) {
    revIn[i] = fwd[paddedLen - 1 - i];
  }
  const bwd = applyBiquadForward(revIn, coeffs);

  const out = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    out[i] = bwd[paddedLen - 1 - (pad + i)];
  }
  return out;
}

/**
 * Zero-phase 4th-order Butterworth bandpass filter for cardiac BVP signals.
 */
export function bandpassZeroPhase(signal, sampleRateHz, lowHz = 0.7, highHz = 3.5) {
  if (signal.length < 12 || sampleRateHz <= 2 * highHz) {
    return new Float64Array(signal);
  }
  const hp = designButterworthHighpassBiquad(lowHz, sampleRateHz);
  const lp = designButterworthLowpassBiquad(highHz, sampleRateHz);
  return filtfiltBiquad(filtfiltBiquad(signal, hp), lp);
}

/**
 * Multi-pass centered moving average smoothing (from heartbeat-master opencv.cpp).
 */
export function movingAverage(signal, radius, passes = 2) {
  const n = signal.length;
  if (n < 3 || radius < 1) return new Float64Array(signal);

  let curr = new Float64Array(signal);
  for (let p = 0; p < passes; p += 1) {
    const next = new Float64Array(n);
    for (let i = 0; i < n; i += 1) {
      const start = Math.max(0, i - radius);
      const end = Math.min(n - 1, i + radius);
      let sum = 0;
      for (let k = start; k <= end; k += 1) sum += curr[k];
      next[i] = sum / (end - start + 1);
    }
    curr = next;
  }
  return curr;
}

export function computeMean(arr) {
  if (arr.length === 0) return 0;
  let sum = 0;
  for (let i = 0; i < arr.length; i += 1) sum += arr[i];
  return sum / arr.length;
}

export function computeStd(arr, mean) {
  if (arr.length < 2) return 0;
  const m = mean ?? computeMean(arr);
  let sumSq = 0;
  for (let i = 0; i < arr.length; i += 1) {
    const d = arr[i] - m;
    sumSq += d * d;
  }
  return Math.sqrt(sumSq / arr.length);
}

export function zScoreNormalize(arr) {
  const n = arr.length;
  const out = new Float64Array(n);
  if (n === 0) return out;
  const mean = computeMean(arr);
  const std = computeStd(arr, mean);
  if (std < 1e-10) return out;
  for (let i = 0; i < n; i += 1) {
    out[i] = (arr[i] - mean) / std;
  }
  return out;
}

/**
 * Catmull-Rom cubic spline upsampling for sub-frame HRV peak localization (e.g., 30 Hz -> 240 Hz).
 */
export function upsampleCubicCatmullRom(signal, factor = 8) {
  const n = signal.length;
  if (n < 4 || factor <= 1) return new Float64Array(signal);

  const outLen = (n - 1) * factor + 1;
  const out = new Float64Array(outLen);

  for (let i = 0; i < n - 1; i += 1) {
    const p0 = signal[Math.max(0, i - 1)];
    const p1 = signal[i];
    const p2 = signal[i + 1];
    const p3 = signal[Math.min(n - 1, i + 2)];

    for (let step = 0; step < factor; step += 1) {
      const t = step / factor;
      const t2 = t * t;
      const t3 = t2 * t;
      out[i * factor + step] =
        0.5 *
        (2 * p1 +
          (-p0 + p2) * t +
          (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 +
          (-p0 + 3 * p1 - 3 * p2 + p3) * t3);
    }
  }
  out[outLen - 1] = signal[n - 1];
  return out;
}
