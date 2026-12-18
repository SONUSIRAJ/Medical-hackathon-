/**
 * Stateful Multi-ROI, Multi-Algorithm rPPG Estimation Engine v2
 * Combines sRGB-linearized Forehead + Left/Right Cheek ROIs, 30 Hz uniform resampling,
 * signal-level multi-ROI waveform fusion, POS / Sliding-Window CHROM / OMIT / LGI /
 * JADE ICA / PCA / Green (+ optional ONNX neural BVP), Welch + harmonic-comb FFT,
 * 2-state 1D Kalman frequency tracker, and a 60s rolling buffer for 240 Hz cubic HRV.
 */

import {
  extractChromBvp,
  extractGreenBvp,
  extractJadeIcaBvp,
  extractLgiBvp,
  extractOmitBvp,
  extractPcaBvp,
  extractPosBvp
} from './algorithms.js';
import { analyzeCardiacSpectrum, fuseCardiacSpectra } from './fft.js';
import {
  computeMeasuredFps,
  denoiseStepJumps,
  resampleUniformRgb,
  zScoreNormalize
} from './filters.js';
import { extractHrvMetrics } from './hrv.js';

const TARGET_FS = 30;
const MIN_WINDOW_SEC = 5;
const MAX_WINDOW_SEC = 11;
const HRV_WINDOW_SEC = 60;
const DISPLAY_WAVEFORM_SAMPLES = 180;

function createEmptyRoiBuffer() {
  return {
    timestamps: [],
    r: [],
    g: [],
    b: [],
    jumps: [],
    pixelCounts: [],
    glareRatios: [],
    skinRatios: [],
    meanLumas: []
  };
}

function trimBufferToDuration(buf, latestT, maxMs) {
  const cutoff = latestT - maxMs;
  while (buf.timestamps.length > 0 && buf.timestamps[0] < cutoff) {
    buf.timestamps.shift();
    buf.r.shift();
    buf.g.shift();
    buf.b.shift();
    buf.jumps.shift();
    buf.pixelCounts.shift();
    buf.glareRatios.shift();
    buf.skinRatios.shift();
    buf.meanLumas.shift();
  }
}

function weightedMedian(items) {
  if (items.length === 0) return null;
  const sorted = [...items].sort((a, b) => a.value - b.value);
  const totalW = sorted.reduce((acc, it) => acc + it.weight, 0);
  if (totalW <= 0) return sorted[Math.floor(sorted.length / 2)].value;
  let cum = 0;
  for (const it of sorted) {
    cum += it.weight;
    if (cum >= totalW / 2) return it.value;
  }
  return sorted[sorted.length - 1].value;
}

/**
 * Over-damped 1-state SQI-adaptive Kalman tracker with Huber spike gating
 * and sustained-shift detection (eliminates velocity-state overshoot and random jitter
 * while tracking real physiological heart rate transitions within ~2-3s).
 */
class KalmanBpmTracker {
  constructor() {
    this.reset();
  }

  reset() {
    this.bpm = null;
    this.p = 25;
    this.lastT = null;
    this.shiftDir = 0;
    this.shiftStreak = 0;
  }

  update(measuredBpm, sqi, timestampMs) {
    if (measuredBpm === null || !Number.isFinite(measuredBpm)) return this.bpm;
    const clampedMeas = Math.max(42, Math.min(210, measuredBpm));

    if (this.bpm === null || this.lastT === null) {
      this.bpm = clampedMeas;
      this.p = 18;
      this.lastT = timestampMs;
      this.shiftDir = 0;
      this.shiftStreak = 0;
      return this.bpm;
    }

    const dt = Math.max(0.05, Math.min(2.0, (timestampMs - this.lastT) / 1000));
    this.lastT = timestampMs;

    const innov = clampedMeas - this.bpm;
    const absInnov = Math.abs(innov);

    if (absInnov > 6) {
      const dir = Math.sign(innov);
      if (dir === this.shiftDir) {
        this.shiftStreak += 1;
      } else {
        this.shiftDir = dir;
        this.shiftStreak = 1;
      }
    } else {
      this.shiftDir = 0;
      this.shiftStreak = 0;
    }

    // Confirm genuine sustained shifts after >=3 consecutive consistent updates
    const isConfirmedShift = this.shiftStreak >= 3 && sqi >= 42;
    const qPerSec = isConfirmedShift ? 3.2 : 0.85;
    const pPred = this.p + qPerSec * dt;

    const confNorm = Math.max(0.18, Math.min(1, sqi / 100));
    let R = 28 / (confNorm * confNorm);

    // Huber-style spike damping for isolated transient jumps
    if (absInnov > 7.5 && !isConfirmedShift) {
      const scale = 1 + (absInnov - 7.5) * 0.6;
      R *= scale * scale;
    } else if (isConfirmedShift) {
      R *= 0.45;
    }

    const kGain = pPred / (pPred + R);
    this.bpm = Math.max(42, Math.min(210, this.bpm + kGain * innov));
    this.p = Math.max(0.2, (1 - kGain) * pPred);

    return this.bpm;
  }
}

export class RppgEngine {
  constructor() {
    this.mode = 'auto'; // 'auto' | 'pos' | 'chrom' | 'omit' | 'lgi' | 'jade_ica' | 'pca' | 'green' | 'neural'
    this.minWindowSec = MIN_WINDOW_SEC;
    this.maxWindowSec = MAX_WINDOW_SEC;
    this.kalman = new KalmanBpmTracker();
    this.reset();
  }

  setMode(mode) {
    this.mode = mode || 'auto';
  }

  setWindowSeconds(seconds) {
    const minSec = Math.max(4, Math.min(10, Number(seconds) || MIN_WINDOW_SEC));
    this.minWindowSec = minSec;
    this.maxWindowSec = Math.max(10, minSec * 2);
  }

  reset() {
    this.roiBuffers = {
      forehead: createEmptyRoiBuffer(),
      leftCheek: createEmptyRoiBuffer(),
      rightCheek: createEmptyRoiBuffer()
    };
    this.hrvRoiBuffers = {
      forehead: createEmptyRoiBuffer(),
      leftCheek: createEmptyRoiBuffer(),
      rightCheek: createEmptyRoiBuffer()
    };
    this.allTimestamps = [];
    this.motionScores = [];
    this.neuralBvp = null; // Optional { timestampsMs, signal, bpm, sqi } from ONNX runner
    this.smoothedBpm = null;
    this.displayedBpm = null;
    this.lastSelectedAlg = 'pos';
    this.kalman.reset();
    this.bpmHistory = [];
    this.sessionBpms = [];
    this.lastFaceDetected = false;
    this.lastValidRoi = {
      forehead: false,
      leftCheek: false,
      rightCheek: false
    };
  }

  setNeuralEstimate(neuralEstimate) {
    this.neuralBvp = neuralEstimate || null;
  }

  pushFrame(sample) {
    const t = sample.timestampMs;

    if (
      this.allTimestamps.length > 0 &&
      (t < this.allTimestamps[this.allTimestamps.length - 1] - 250 ||
        t - this.allTimestamps[this.allTimestamps.length - 1] > 1500)
    ) {
      this.reset();
    }

    this.allTimestamps.push(t);
    this.motionScores.push(sample.motionScore || 0);

    const roiNames = ['forehead', 'leftCheek', 'rightCheek'];
    for (const name of roiNames) {
      const roi = sample[name];
      const buf = this.roiBuffers[name];
      const hrvBuf = this.hrvRoiBuffers[name];
      if (sample.faceDetected && roi && roi.pixelCount >= 20) {
        const jump = Boolean(
          sample.rescanJump ||
            !this.lastFaceDetected ||
            !this.lastValidRoi[name] ||
            (sample.motionScore || 0) > 0.028
        );
        // Use exact sRGB-linearized channels when signal brightness is healthy;
        // smoothly protect very dark blue channels (<18 linear) against 8-bit quantization blow-up.
        let rVal = roi.rLin ?? roi.r;
        let gVal = roi.gLin ?? roi.g;
        let bVal = roi.bLin ?? roi.b;
        if (roi.rLin !== undefined && roi.r !== undefined && bVal < 18) {
          const linWeight = Math.max(0, Math.min(1, (bVal - 5) / 13));
          rVal = linWeight * roi.rLin + (1 - linWeight) * roi.r;
          gVal = linWeight * roi.gLin + (1 - linWeight) * roi.g;
          bVal = linWeight * roi.bLin + (1 - linWeight) * roi.b;
        }

        for (const targetBuf of [buf, hrvBuf]) {
          targetBuf.timestamps.push(t);
          targetBuf.r.push(rVal);
          targetBuf.g.push(gVal);
          targetBuf.b.push(bVal);
          targetBuf.jumps.push(jump);
          targetBuf.pixelCounts.push(roi.pixelCount);
          targetBuf.glareRatios.push(roi.glareRatio || 0);
          targetBuf.skinRatios.push(roi.skinRatio ?? 1);
          targetBuf.meanLumas.push(roi.meanLuma || 120);
        }
        this.lastValidRoi[name] = true;
      } else {
        this.lastValidRoi[name] = false;
      }
      trimBufferToDuration(buf, t, this.maxWindowSec * 1000);
      trimBufferToDuration(hrvBuf, t, HRV_WINDOW_SEC * 1000);
    }

    this.lastFaceDetected = Boolean(sample.faceDetected);

    const cutoff = t - this.maxWindowSec * 1000;
    while (this.allTimestamps.length > 0 && this.allTimestamps[0] < cutoff) {
      this.allTimestamps.shift();
      this.motionScores.shift();
    }
  }

  computeRoiAnalysis(roiName) {
    const buf = this.roiBuffers[roiName];
    if (buf.timestamps.length < 30) return null;

    const durationSec = (buf.timestamps[buf.timestamps.length - 1] - buf.timestamps[0]) / 1000;
    if (durationSec < this.minWindowSec) return null;

    const uniform = resampleUniformRgb(
      buf.timestamps,
      buf.r,
      buf.g,
      buf.b,
      buf.jumps,
      TARGET_FS
    );

    if (uniform.r.length < TARGET_FS * this.minWindowSec * 0.85) return null;

    const rClean = denoiseStepJumps(uniform.r, uniform.rescanJumps);
    const gClean = denoiseStepJumps(uniform.g, uniform.rescanJumps);
    const bClean = denoiseStepJumps(uniform.b, uniform.rescanJumps);

    const pos = extractPosBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm);
    const chrom = extractChromBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm);
    const omit = extractOmitBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm);
    const lgi = extractLgiBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm);
    const jade = extractJadeIcaBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm);
    const pca = extractPcaBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm);
    const green = extractGreenBvp(gClean, TARGET_FS, this.smoothedBpm);

    const avgLuma = buf.meanLumas.reduce((a, v) => a + v, 0) / buf.meanLumas.length;
    const avgGlare = buf.glareRatios.reduce((a, v) => a + v, 0) / buf.glareRatios.length;
    const avgSkinRatio =
      buf.skinRatios.length > 0
        ? buf.skinRatios.reduce((a, v) => a + v, 0) / buf.skinRatios.length
        : 1;
    const avgPixels = buf.pixelCounts.reduce((a, v) => a + v, 0) / buf.pixelCounts.length;

    return {
      uniformR: rClean,
      uniformG: gClean,
      uniformB: bClean,
      pos,
      chrom,
      omit,
      lgi,
      jade_ica: jade,
      pca,
      green,
      avgLuma,
      avgGlare,
      avgSkinRatio,
      avgPixels,
      durationSec
    };
  }

  /**
   * Phase-aligned signal-level multi-ROI fusion: aligns each ROI polarity to the
   * highest-SQI anchor ROI and sums waveforms across Forehead + Cheeks *before* FFT.
   */
  fuseMultiRoiSignal(roiMap, availableRois, algKey) {
    if (availableRois.length === 1) {
      return roiMap[availableRois[0]][algKey];
    }

    const entries = availableRois.map((name) => {
      const an = roiMap[name];
      const out = an[algKey];
      const weight =
        Math.pow(Math.max(4, out.spectral.sqi), 1.35) *
        Math.min(1.25, Math.sqrt(an.avgPixels / 400)) *
        Math.max(0.25, an.avgSkinRatio ?? 1) *
        Math.max(0.35, 1 - an.avgGlare);
      return { sig: out.signal, sqi: out.spectral.sqi, weight };
    });

    const minLen = Math.min(...entries.map((e) => e.sig.length));
    if (minLen < 32) {
      return roiMap[availableRois[0]][algKey];
    }

    let anchor = entries[0];
    for (const e of entries) {
      if (e.sqi > anchor.sqi) anchor = e;
    }
    const anchorOff = anchor.sig.length - minLen;

    const fused = new Float64Array(minLen);
    let totalW = 0;
    for (const e of entries) {
      const offset = e.sig.length - minLen;
      let dot = 0;
      for (let i = 0; i < minLen; i += 1) {
        dot += e.sig[offset + i] * anchor.sig[anchorOff + i];
      }
      const sign = dot < 0 ? -1 : 1;
      for (let i = 0; i < minLen; i += 1) {
        fused[i] += sign * e.sig[offset + i] * e.weight;
      }
      totalW += e.weight;
    }

    if (totalW > 0) {
      for (let i = 0; i < minLen; i += 1) fused[i] /= totalW;
    }

    const normed = zScoreNormalize(fused);
    const spectral = analyzeCardiacSpectrum(normed, TARGET_FS, 4096, this.smoothedBpm);
    return { algorithm: algKey, signal: normed, spectral };
  }

  computeLongWindowHrv(primaryRoiName, algKey) {
    const buf = this.hrvRoiBuffers[primaryRoiName];
    if (!buf || buf.timestamps.length < 45) return null;
    const durSec = (buf.timestamps[buf.timestamps.length - 1] - buf.timestamps[0]) / 1000;
    if (durSec < 10) return null;

    const uniform = resampleUniformRgb(buf.timestamps, buf.r, buf.g, buf.b, buf.jumps, TARGET_FS);
    const rClean = denoiseStepJumps(uniform.r, uniform.rescanJumps);
    const gClean = denoiseStepJumps(uniform.g, uniform.rescanJumps);
    const bClean = denoiseStepJumps(uniform.b, uniform.rescanJumps);

    const extractors = {
      pos: () => extractPosBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm),
      chrom: () => extractChromBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm),
      omit: () => extractOmitBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm),
      lgi: () => extractLgiBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm),
      jade_ica: () => extractJadeIcaBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm),
      pca: () => extractPcaBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm),
      green: () => extractGreenBvp(gClean, TARGET_FS, this.smoothedBpm)
    };
    const out = (extractors[algKey] || extractors.pos)();
    return {
      hrv: extractHrvMetrics(out.signal, TARGET_FS, this.smoothedBpm),
      hrvWindowSec: Math.round(durSec * 10) / 10
    };
  }

  computeMetrics() {
    const fps = this.allTimestamps.length >= 2 ? computeMeasuredFps(this.allTimestamps) : 0;
    const latestT = this.allTimestamps.length > 0 ? this.allTimestamps[this.allTimestamps.length - 1] : 0;
    const recentMotionWindow = this.motionScores.slice(-30);
    const recentMotion =
      recentMotionWindow.length > 0
        ? recentMotionWindow.reduce((a, v) => a + v, 0) / recentMotionWindow.length
        : 0;

    const roiMap = {
      forehead: this.computeRoiAnalysis('forehead'),
      leftCheek: this.computeRoiAnalysis('leftCheek'),
      rightCheek: this.computeRoiAnalysis('rightCheek')
    };

    const availableRois = ['forehead', 'leftCheek', 'rightCheek'].filter((k) => roiMap[k] !== null);

    const longestDuration = Math.max(
      0,
      ...['forehead', 'leftCheek', 'rightCheek'].map((k) => {
        const ts = this.roiBuffers[k].timestamps;
        return ts.length >= 2 ? (ts[ts.length - 1] - ts[0]) / 1000 : 0;
      })
    );
    const bufferProgress = Math.max(0, Math.min(1, longestDuration / this.minWindowSec));

    if (!this.lastFaceDetected && availableRois.length === 0) {
      return this.emptyMetrics(
        'searching',
        'Align your face inside the frame',
        fps,
        bufferProgress,
        longestDuration
      );
    }

    if (availableRois.length === 0) {
      return this.emptyMetrics(
        'calibrating',
        `Collecting initial pulse signal (${Math.round(bufferProgress * 100)}%)...`,
        fps,
        bufferProgress,
        longestDuration
      );
    }

    const roiQualities = { forehead: 0, leftCheek: 0, rightCheek: 0 };
    let primaryRoiName = availableRois[0];
    let primaryRoiScore = -1;

    for (const name of availableRois) {
      const an = roiMap[name];
      const roiBestSqi = Math.max(an.pos.spectral.sqi, an.chrom.spectral.sqi, an.omit.spectral.sqi);
      const pixelBonus = Math.min(1.15, Math.sqrt(an.avgPixels / 400));
      const skinBonus = Math.max(0.3, an.avgSkinRatio ?? 1);
      const glarePenalty = Math.max(0.5, 1 - an.avgGlare);
      const score = roiBestSqi * pixelBonus * skinBonus * glarePenalty;
      roiQualities[name] = Math.round(roiBestSqi);
      if (score > primaryRoiScore) {
        primaryRoiScore = score;
        primaryRoiName = name;
      }
    }

    const primaryAn = roiMap[primaryRoiName];
    const isLowLight = primaryAn.avgLuma < 34;
    const isHighMotion = recentMotion > 0.032;

    // Signal-level multi-ROI waveform fusion across Forehead + Left Cheek + Right Cheek
    const fusedPos = this.fuseMultiRoiSignal(roiMap, availableRois, 'pos');
    const fusedChrom = this.fuseMultiRoiSignal(roiMap, availableRois, 'chrom');
    const fusedOmit = this.fuseMultiRoiSignal(roiMap, availableRois, 'omit');
    const fusedLgi = this.fuseMultiRoiSignal(roiMap, availableRois, 'lgi');
    const fusedJade = this.fuseMultiRoiSignal(roiMap, availableRois, 'jade_ica');
    const fusedPca = this.fuseMultiRoiSignal(roiMap, availableRois, 'pca');
    const fusedGreen = this.fuseMultiRoiSignal(roiMap, availableRois, 'green');

    const methodOutputs = {
      pos: fusedPos,
      chrom: fusedChrom,
      omit: fusedOmit,
      lgi: fusedLgi,
      jade_ica: fusedJade,
      pca: fusedPca,
      green: fusedGreen
    };

    if (this.neuralBvp?.signal?.length >= 32) {
      methodOutputs.neural = this.neuralBvp;
    }

    const toEst = (out) => ({
      bpm: out?.spectral?.bpm ? Math.round(out.spectral.bpm * 10) / 10 : null,
      sqi: out?.spectral?.sqi ? Math.round(out.spectral.sqi) : 0
    });

    const methodEstimates = {
      pos: toEst(fusedPos),
      chrom: toEst(fusedChrom),
      omit: toEst(fusedOmit),
      lgi: toEst(fusedLgi),
      jade_ica: toEst(fusedJade),
      pca: toEst(fusedPca),
      green: toEst(fusedGreen),
      neural: toEst(methodOutputs.neural)
    };

    let selectedAlg;
    let instantBpm = null;
    let confidence = 0;
    let displayOutput;
    let displaySpectrum = [];

    if (this.mode !== 'auto' && methodOutputs[this.mode]) {
      selectedAlg = this.mode;
      displayOutput = methodOutputs[selectedAlg];
      instantBpm = displayOutput.spectral.bpm;
      confidence = Math.round(displayOutput.spectral.sqi);
      displaySpectrum = displayOutput.spectral.spectrum;
    } else {
      // Chrominance/subspace physics methods cancel illumination & motion natively;
      // luminance-sensitive methods (green, pca, jade_ica) are gated against chrominance consensus.
      const physWeights = {
        neural: 1.6,
        pos: 1.5,
        chrom: 1.4,
        omit: 1.35,
        lgi: 1.35
      };

      const physSpectralEntries = [];
      for (const [alg, mult] of Object.entries(physWeights)) {
        const out = methodOutputs[alg];
        if (Number.isFinite(out?.spectral?.bpm)) {
          physSpectralEntries.push({
            alg,
            out,
            spectral: out.spectral,
            weight: Math.pow(Math.max(1, out.spectral.sqi) + 4, 1.8) * mult
          });
        }
      }

      const consensusSpectral = fuseCardiacSpectra(
        physSpectralEntries,
        TARGET_FS,
        4096,
        this.smoothedBpm
      );
      const physMedian = weightedMedian(
        physSpectralEntries.map((e) => ({ value: e.spectral.bpm, weight: e.weight }))
      );

      const candidates = [];
      const biasMap = {
        neural: 1.6,
        pos: 1.5,
        chrom: 1.4,
        omit: 1.35,
        lgi: 1.35,
        jade_ica: 0.65,
        pca: 0.55,
        green: 0.35
      };
      for (const [alg, out] of Object.entries(methodOutputs)) {
        if (Number.isFinite(out?.spectral?.bpm)) {
          let w = Math.pow(out.spectral.sqi + 4, 1.8) * (biasMap[alg] || 1.0);
          // Penalize non-chrominance methods if they lock onto brightness motion away from chrominance consensus
          if (
            !physWeights[alg] &&
            physMedian !== null &&
            Math.abs(out.spectral.bpm - physMedian) > 8
          ) {
            w *= 0.15;
          }
          candidates.push({ alg, out, weight: w });
        }
      }

      const anchorRef =
        Number.isFinite(consensusSpectral?.bpm) && (consensusSpectral?.sqi ?? 0) >= 24
          ? consensusSpectral.bpm
          : weightedMedian(candidates.map((c) => ({ value: c.out.spectral.bpm, weight: c.weight })));

      if (anchorRef !== null && candidates.length > 0) {
        const inliers = candidates.filter((c) => Math.abs(c.out.spectral.bpm - anchorRef) <= 6);
        const activePool = inliers.length > 0 ? inliers : candidates;

        let wSum = 0;
        let bpmSum = 0;
        let sqiSum = 0;
        for (const c of activePool) {
          bpmSum += c.out.spectral.bpm * c.weight;
          sqiSum += c.out.spectral.sqi * c.weight;
          wSum += c.weight;
        }
        const pooledBpm = wSum > 0 ? bpmSum / wSum : anchorRef;
        instantBpm =
          Number.isFinite(consensusSpectral?.bpm) && Math.abs(consensusSpectral.bpm - anchorRef) <= 6
            ? 0.55 * consensusSpectral.bpm + 0.45 * pooledBpm
            : pooledBpm;

        const agreementRatio = inliers.length / Math.max(1, physSpectralEntries.length);
        const baseSqi =
          Number.isFinite(consensusSpectral?.sqi) && consensusSpectral.sqi > 0
            ? Math.max(wSum > 0 ? sqiSum / wSum : 0, consensusSpectral.sqi)
            : wSum > 0
              ? sqiSum / wSum
              : 0;
        confidence = Math.round(
          Math.max(0, Math.min(100, baseSqi * (0.8 + 0.22 * Math.min(1, agreementRatio))))
        );

        activePool.sort((a, b) => b.weight - a.weight);
        // Prefer prior active method if within 15% of top weight so UI badges don't flicker
        const prevChoice = activePool.find((c) => c.alg === this.lastSelectedAlg);
        const chosen =
          prevChoice && prevChoice.weight >= activePool[0].weight * 0.85 ? prevChoice : activePool[0];
        this.lastSelectedAlg = chosen.alg;
        selectedAlg = chosen.alg;
        displayOutput = chosen.out;
        displaySpectrum =
          consensusSpectral?.spectrum?.length > 0
            ? consensusSpectral.spectrum
            : chosen.out.spectral.spectrum;
      } else {
        selectedAlg = 'pos';
        displayOutput = fusedPos;
        displaySpectrum = fusedPos.spectral.spectrum;
      }
    }

    if (isHighMotion) confidence = Math.max(0, Math.round(confidence * 0.55));
    if (isLowLight) confidence = Math.max(0, Math.round(confidence * 0.72));

    const minUpdateSqi = this.smoothedBpm === null ? 24 : 32;
    if (instantBpm !== null && confidence >= minUpdateSqi) {
      this.bpmHistory.push({ bpm: instantBpm, sqi: confidence });
      if (this.bpmHistory.length > 10) this.bpmHistory.shift();

      const lenHist = this.bpmHistory.length;
      const histMedian = weightedMedian(
        this.bpmHistory.map((h, idx) => ({
          value: h.bpm,
          weight: Math.max(10, h.sqi) * Math.pow(0.88, lenHist - 1 - idx)
        }))
      );
      const fusedMeas = histMedian !== null ? 0.55 * histMedian + 0.45 * instantBpm : instantBpm;
      this.smoothedBpm = this.kalman.update(fusedMeas, confidence, latestT);

      if (this.smoothedBpm !== null) {
        if (this.displayedBpm === null || Math.abs(this.smoothedBpm - this.displayedBpm) >= 0.65) {
          this.displayedBpm = Math.round(this.smoothedBpm);
        }
        if (confidence >= 45) {
          this.sessionBpms.push(this.displayedBpm);
          if (this.sessionBpms.length > 300) this.sessionBpms.shift();
        }
      }
    }

    let hrv = { meanIbiMs: null, rmssdMs: null, sdnnMs: null };
    let hrvWindowSec = Math.round(longestDuration * 10) / 10;
    if (confidence >= 45) {
      const longHrv = this.computeLongWindowHrv(primaryRoiName, selectedAlg === 'neural' ? 'pos' : selectedAlg);
      if (longHrv && longHrv.hrv.meanIbiMs !== null) {
        hrv = longHrv.hrv;
        hrvWindowSec = longHrv.hrvWindowSec;
      } else {
        hrv = extractHrvMetrics(displayOutput.signal, TARGET_FS, this.smoothedBpm);
      }
    }

    const bvpSlice = displayOutput.signal.slice(
      Math.max(0, displayOutput.signal.length - DISPLAY_WAVEFORM_SAMPLES)
    );
    const rawGreenNorm = zScoreNormalize(primaryAn.uniformG);
    const rawGreenSlice = rawGreenNorm.slice(
      Math.max(0, rawGreenNorm.length - DISPLAY_WAVEFORM_SAMPLES)
    );

    let sessionMinBpm = null;
    let sessionMeanBpm = null;
    let sessionMaxBpm = null;
    if (this.sessionBpms.length > 0) {
      sessionMinBpm = Math.min(...this.sessionBpms);
      sessionMaxBpm = Math.max(...this.sessionBpms);
      sessionMeanBpm = Math.round(
        this.sessionBpms.reduce((a, b) => a + b, 0) / this.sessionBpms.length
      );
    }

    let trackingState = 'locked';
    let statusMessage = 'Signal locked — hold steady for highest precision';
    if (isHighMotion) {
      trackingState = 'hold_still';
      statusMessage = 'Head movement detected — please hold steady';
    } else if (isLowLight) {
      trackingState = 'low_light';
      statusMessage = 'Low illumination — face a brighter light source';
    } else if (confidence < 35) {
      trackingState = 'calibrating';
      statusMessage = 'Refining pulse lock — keep face relaxed and evenly lit';
    }

    return {
      bpm: this.displayedBpm ?? (this.smoothedBpm !== null ? Math.round(this.smoothedBpm) : null),
      instantBpm: instantBpm !== null ? Math.round(instantBpm * 10) / 10 : null,
      confidence,
      fps: Math.round(fps * 10) / 10,
      avgLuma: Math.round(primaryAn.avgLuma),
      trackingState,
      statusMessage,
      activeMethod: selectedAlg,
      methodEstimates,
      roiQualities,
      waveform: Array.from(bvpSlice),
      rawGreenWaveform: Array.from(rawGreenSlice),
      spectrum: displaySpectrum,
      hrvRmssdMs: hrv.rmssdMs,
      hrvSdnnMs: hrv.sdnnMs,
      meanIbiMs: hrv.meanIbiMs,
      hrvWindowSeconds: hrvWindowSec,
      sessionMinBpm,
      sessionMeanBpm,
      sessionMaxBpm,
      bufferProgress,
      windowSeconds: Math.round(longestDuration * 10) / 10
    };
  }

  emptyMetrics(trackingState, statusMessage, fps, bufferProgress, windowSeconds) {
    return {
      bpm: this.displayedBpm ?? (this.smoothedBpm !== null ? Math.round(this.smoothedBpm) : null),
      instantBpm: null,
      confidence: 0,
      fps: Math.round(fps * 10) / 10,
      avgLuma: 0,
      trackingState,
      statusMessage,
      activeMethod: this.mode === 'auto' ? 'pos' : this.mode,
      methodEstimates: {
        pos: { bpm: null, sqi: 0 },
        chrom: { bpm: null, sqi: 0 },
        omit: { bpm: null, sqi: 0 },
        lgi: { bpm: null, sqi: 0 },
        jade_ica: { bpm: null, sqi: 0 },
        pca: { bpm: null, sqi: 0 },
        green: { bpm: null, sqi: 0 },
        neural: { bpm: null, sqi: 0 }
      },
      roiQualities: { forehead: 0, leftCheek: 0, rightCheek: 0 },
      waveform: [],
      rawGreenWaveform: [],
      spectrum: [],
      hrvRmssdMs: null,
      hrvSdnnMs: null,
      meanIbiMs: null,
      hrvWindowSeconds: 0,
      sessionMinBpm: null,
      sessionMeanBpm: null,
      sessionMaxBpm: null,
      bufferProgress,
      windowSeconds: Math.round(windowSeconds * 10) / 10
    };
  }
}
