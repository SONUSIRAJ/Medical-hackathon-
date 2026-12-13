/**
 * Stateful Multi-ROI, Multi-Algorithm rPPG Estimation Engine
 * Combines Forehead + Left Cheek + Right Cheek sampling, 30 Hz uniform resampling,
 * step-jump denoising, Tarvainen smoothness-priors detrending, 0.7-3.5 Hz zero-phase
 * Butterworth bandpass, and weighted consensus fusion across POS, CHROM, JADE ICA, PCA, and Green.
 */

import {
  extractChromBvp,
  extractGreenBvp,
  extractJadeIcaBvp,
  extractPcaBvp,
  extractPosBvp
} from './algorithms.js';
import {
  computeMeasuredFps,
  denoiseStepJumps,
  resampleUniformRgb,
  zScoreNormalize
} from './filters.js';
import { extractHrvMetrics } from './hrv.js';

const TARGET_FS = 30;
const MIN_WINDOW_SEC = 5;
const MAX_WINDOW_SEC = 12;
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
    meanLumas: []
  };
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

export class RppgEngine {
  constructor() {
    this.mode = 'auto'; // 'auto' | 'pos' | 'chrom' | 'jade_ica' | 'pca' | 'green'
    this.minWindowSec = MIN_WINDOW_SEC;
    this.maxWindowSec = MAX_WINDOW_SEC;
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
    this.allTimestamps = [];
    this.motionScores = [];
    this.smoothedBpm = null;
    this.bpmHistory = [];
    this.sessionBpms = [];
    this.lastFaceDetected = false;
    this.lastValidRoi = {
      forehead: false,
      leftCheek: false,
      rightCheek: false
    };
  }

  pushFrame(sample) {
    const t = sample.timestampMs;

    if (
      this.allTimestamps.length > 0 &&
      t - this.allTimestamps[this.allTimestamps.length - 1] > 1500
    ) {
      this.reset();
    }

    this.allTimestamps.push(t);
    this.motionScores.push(sample.motionScore || 0);

    const roiNames = ['forehead', 'leftCheek', 'rightCheek'];
    for (const name of roiNames) {
      const roi = sample[name];
      const buf = this.roiBuffers[name];
      if (sample.faceDetected && roi && roi.pixelCount >= 20) {
        const jump = Boolean(
          sample.rescanJump || !this.lastFaceDetected || !this.lastValidRoi[name]
        );
        buf.timestamps.push(t);
        buf.r.push(roi.r);
        buf.g.push(roi.g);
        buf.b.push(roi.b);
        buf.jumps.push(jump);
        buf.pixelCounts.push(roi.pixelCount);
        buf.glareRatios.push(roi.glareRatio || 0);
        buf.meanLumas.push(roi.meanLuma || 120);
        this.lastValidRoi[name] = true;
      } else {
        this.lastValidRoi[name] = false;
      }
      this.trimRoiBuffer(buf, t);
    }

    this.lastFaceDetected = Boolean(sample.faceDetected);

    const cutoff = t - this.maxWindowSec * 1000;
    while (this.allTimestamps.length > 0 && this.allTimestamps[0] < cutoff) {
      this.allTimestamps.shift();
      this.motionScores.shift();
    }
  }

  trimRoiBuffer(buf, nowMs) {
    const cutoff = nowMs - this.maxWindowSec * 1000;
    while (buf.timestamps.length > 0 && buf.timestamps[0] < cutoff) {
      buf.timestamps.shift();
      buf.r.shift();
      buf.g.shift();
      buf.b.shift();
      buf.jumps.shift();
      buf.pixelCounts.shift();
      buf.glareRatios.shift();
      buf.meanLumas.shift();
    }
  }

  computeRoiAnalysis(name) {
    const buf = this.roiBuffers[name];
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
    const jade = extractJadeIcaBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm);
    const pca = extractPcaBvp(rClean, gClean, bClean, TARGET_FS, this.smoothedBpm);
    const green = extractGreenBvp(gClean, TARGET_FS, this.smoothedBpm);

    const avgLuma = buf.meanLumas.reduce((a, v) => a + v, 0) / buf.meanLumas.length;
    const avgGlare = buf.glareRatios.reduce((a, v) => a + v, 0) / buf.glareRatios.length;
    const avgPixels = buf.pixelCounts.reduce((a, v) => a + v, 0) / buf.pixelCounts.length;

    return {
      uniformR: rClean,
      uniformG: gClean,
      uniformB: bClean,
      pos,
      chrom,
      jade,
      pca,
      green,
      avgLuma,
      avgGlare,
      avgPixels,
      durationSec
    };
  }

  computeMetrics() {
    const fps = this.allTimestamps.length >= 2 ? computeMeasuredFps(this.allTimestamps) : 0;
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
      const roiBestSqi = Math.max(an.pos.spectral.sqi, an.chrom.spectral.sqi);
      const pixelBonus = Math.min(1.15, Math.sqrt(an.avgPixels / 400));
      const glarePenalty = Math.max(0.5, 1 - an.avgGlare);
      const score = roiBestSqi * pixelBonus * glarePenalty;
      roiQualities[name] = Math.round(roiBestSqi);
      if (score > primaryRoiScore) {
        primaryRoiScore = score;
        primaryRoiName = name;
      }
    }

    const primaryAn = roiMap[primaryRoiName];
    const isLowLight = primaryAn.avgLuma < 36;
    const isHighMotion = recentMotion > 0.032;

    const methodOutputs = {
      pos: primaryAn.pos,
      chrom: primaryAn.chrom,
      jade_ica: primaryAn.jade,
      pca: primaryAn.pca,
      green: primaryAn.green
    };

    const methodEstimates = {
      pos: {
        bpm: primaryAn.pos.spectral.bpm ? Math.round(primaryAn.pos.spectral.bpm * 10) / 10 : null,
        sqi: Math.round(primaryAn.pos.spectral.sqi)
      },
      chrom: {
        bpm: primaryAn.chrom.spectral.bpm ? Math.round(primaryAn.chrom.spectral.bpm * 10) / 10 : null,
        sqi: Math.round(primaryAn.chrom.spectral.sqi)
      },
      jade_ica: {
        bpm: primaryAn.jade.spectral.bpm ? Math.round(primaryAn.jade.spectral.bpm * 10) / 10 : null,
        sqi: Math.round(primaryAn.jade.spectral.sqi)
      },
      pca: {
        bpm: primaryAn.pca.spectral.bpm ? Math.round(primaryAn.pca.spectral.bpm * 10) / 10 : null,
        sqi: Math.round(primaryAn.pca.spectral.sqi)
      },
      green: {
        bpm: primaryAn.green.spectral.bpm ? Math.round(primaryAn.green.spectral.bpm * 10) / 10 : null,
        sqi: Math.round(primaryAn.green.spectral.sqi)
      }
    };

    let selectedAlg;
    let instantBpm = null;
    let confidence = 0;
    let displayOutput;
    let displaySpectrum = [];

    if (this.mode !== 'auto') {
      selectedAlg = this.mode;
      displayOutput = methodOutputs[selectedAlg] || primaryAn.pos;
      instantBpm = displayOutput.spectral.bpm;
      confidence = Math.round(displayOutput.spectral.sqi);
      displaySpectrum = displayOutput.spectral.spectrum;
    } else {
      const candidates = [];
      for (const name of availableRois) {
        const an = roiMap[name];
        const roiReliability =
          Math.min(1.2, Math.sqrt(an.avgPixels / 450)) * Math.max(0.5, 1 - an.avgGlare);

        if (an.pos.spectral.bpm !== null) {
          candidates.push({
            alg: 'pos',
            out: an.pos,
            weight: Math.pow(an.pos.spectral.sqi + 5, 1.8) * 1.25 * roiReliability
          });
        }
        if (an.chrom.spectral.bpm !== null) {
          candidates.push({
            alg: 'chrom',
            out: an.chrom,
            weight: Math.pow(an.chrom.spectral.sqi + 5, 1.8) * 1.15 * roiReliability
          });
        }
      }

      if (primaryAn.jade.spectral.bpm !== null) {
        candidates.push({
          alg: 'jade_ica',
          out: primaryAn.jade,
          weight: Math.pow(primaryAn.jade.spectral.sqi + 5, 1.6) * 0.95
        });
      }
      if (primaryAn.pca.spectral.bpm !== null) {
        candidates.push({
          alg: 'pca',
          out: primaryAn.pca,
          weight: Math.pow(primaryAn.pca.spectral.sqi + 5, 1.5) * 0.85
        });
      }
      if (primaryAn.green.spectral.bpm !== null) {
        candidates.push({
          alg: 'green',
          out: primaryAn.green,
          weight: Math.pow(primaryAn.green.spectral.sqi + 5, 1.5) * 0.85
        });
      }

      const medianAnchor = weightedMedian(
        candidates.map((c) => ({ value: c.out.spectral.bpm, weight: c.weight }))
      );

      if (medianAnchor !== null && candidates.length > 0) {
        const inliers = candidates.filter((c) => Math.abs(c.out.spectral.bpm - medianAnchor) <= 7);
        const activePool = inliers.length > 0 ? inliers : candidates;

        let wSum = 0;
        let bpmSum = 0;
        let sqiSum = 0;
        for (const c of activePool) {
          bpmSum += c.out.spectral.bpm * c.weight;
          sqiSum += c.out.spectral.sqi * c.weight;
          wSum += c.weight;
        }
        instantBpm = wSum > 0 ? bpmSum / wSum : medianAnchor;

        const agreementRatio = inliers.length / Math.max(1, candidates.length);
        const baseSqi = wSum > 0 ? sqiSum / wSum : 0;
        confidence = Math.round(
          Math.max(0, Math.min(100, baseSqi * (0.82 + 0.28 * agreementRatio)))
        );

        activePool.sort((a, b) => b.weight - a.weight);
        selectedAlg = activePool[0].alg;
        displayOutput = activePool[0].out;
        displaySpectrum = activePool[0].out.spectral.spectrum;
      } else {
        selectedAlg = 'pos';
        displayOutput = primaryAn.pos;
        displaySpectrum = primaryAn.pos.spectral.spectrum;
      }
    }

    if (isHighMotion) confidence = Math.max(0, Math.round(confidence * 0.6));
    if (isLowLight) confidence = Math.max(0, Math.round(confidence * 0.75));

    if (instantBpm !== null && confidence >= 22) {
      this.bpmHistory.push({ bpm: instantBpm, sqi: confidence });
      if (this.bpmHistory.length > 8) this.bpmHistory.shift();

      const histMedian = weightedMedian(
        this.bpmHistory.map((h) => ({ value: h.bpm, weight: Math.max(10, h.sqi) }))
      );
      const target = histMedian !== null ? 0.65 * histMedian + 0.35 * instantBpm : instantBpm;

      if (this.smoothedBpm === null) {
        this.smoothedBpm = target;
      } else {
        const alpha = confidence >= 60 ? 0.35 : confidence >= 40 ? 0.22 : 0.12;
        const maxStep = confidence >= 65 ? 8 : 4;
        const rawDelta = target - this.smoothedBpm;
        const clampedDelta = Math.max(-maxStep, Math.min(maxStep, rawDelta));
        this.smoothedBpm += alpha * clampedDelta;
      }

      if (confidence >= 45 && this.smoothedBpm !== null) {
        this.sessionBpms.push(Math.round(this.smoothedBpm));
        if (this.sessionBpms.length > 300) this.sessionBpms.shift();
      }
    }

    const hrv =
      confidence >= 45
        ? extractHrvMetrics(displayOutput.signal, TARGET_FS, this.smoothedBpm)
        : { meanIbiMs: null, rmssdMs: null, sdnnMs: null };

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
      bpm: this.smoothedBpm !== null ? Math.round(this.smoothedBpm) : null,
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
      sessionMinBpm,
      sessionMeanBpm,
      sessionMaxBpm,
      bufferProgress,
      windowSeconds: Math.round(longestDuration * 10) / 10
    };
  }

  emptyMetrics(trackingState, statusMessage, fps, bufferProgress, windowSeconds) {
    return {
      bpm: this.smoothedBpm !== null ? Math.round(this.smoothedBpm) : null,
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
        jade_ica: { bpm: null, sqi: 0 },
        pca: { bpm: null, sqi: 0 },
        green: { bpm: null, sqi: 0 }
      },
      roiQualities: { forehead: 0, leftCheek: 0, rightCheek: 0 },
      waveform: [],
      rawGreenWaveform: [],
      spectrum: [],
      hrvRmssdMs: null,
      hrvSdnnMs: null,
      meanIbiMs: null,
      sessionMinBpm: null,
      sessionMeanBpm: null,
      sessionMaxBpm: null,
      bufferProgress,
      windowSeconds: Math.round(windowSeconds * 10) / 10
    };
  }
}
