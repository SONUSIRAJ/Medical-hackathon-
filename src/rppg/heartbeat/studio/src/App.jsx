import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Download,
  Heart,
  HelpCircle,
  RotateCcw,
  ScanFace,
  Waves,
  X
} from 'lucide-react';
import CameraFeed from './components/CameraFeed.jsx';
import WaveformChart from './components/WaveformChart.jsx';
import SpectrumChart from './components/SpectrumChart.jsx';
import { NeuralRppgRunner, probeNeuralRuntime } from './rppg/neuralRppg.js';

const INITIAL_METRICS = {
  bpm: null,
  instantBpm: null,
  confidence: 0,
  fps: 0,
  trackingState: 'idle',
  statusMessage: 'Press Start to begin touchless heart rate scan',
  activeMethod: 'pos',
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
  bufferProgress: 0,
  windowSeconds: 0
};

const ALGORITHMS = [
  {
    id: 'auto',
    label: 'Auto Ensemble',
    desc: 'Signal-fused Multi-ROI + Kalman tracker (POS · Sliding CHROM · OMIT · LGI · JADE ICA)'
  },
  {
    id: 'pos',
    label: 'POS',
    desc: 'Plane-Orthogonal-to-Skin with sRGB linearization'
  },
  {
    id: 'chrom',
    label: 'CHROM',
    desc: 'Sliding-window 1.6s overlap-add chrominance projection'
  },
  {
    id: 'omit',
    label: 'OMIT',
    desc: 'Orthogonal Matrix Image Transformation (QR subspace projection)'
  },
  {
    id: 'lgi',
    label: 'LGI',
    desc: 'Local Group Invariance (color-invariant eigenvector complement)'
  },
  {
    id: 'jade_ica',
    label: 'JADE ICA',
    desc: '4th-order cumulant blind source separation'
  },
  {
    id: 'pca',
    label: 'PCA',
    desc: 'Principal component separation'
  },
  {
    id: 'green',
    label: 'Green',
    desc: 'sRGB-linearized hemoglobin green channel'
  },
  {
    id: 'neural',
    label: 'Neural (ONNX)',
    desc: 'In-browser EfficientPhys/PhysNet ONNX via WebGPU/WASM (optional .onnx)'
  }
];

function classifyBpm(bpm) {
  if (bpm === null) {
    return {
      label: 'Awaiting Lock',
      colorClass: 'border-slate-700 bg-slate-800/80 text-slate-300'
    };
  }
  if (bpm < 60) {
    return {
      label: 'Resting / Low',
      colorClass: 'border-sky-500/40 bg-sky-500/15 text-sky-300'
    };
  }
  if (bpm <= 100) {
    return {
      label: 'Normal Resting',
      colorClass: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
    };
  }
  if (bpm <= 135) {
    return {
      label: 'Elevated',
      colorClass: 'border-amber-500/40 bg-amber-500/15 text-amber-300'
    };
  }
  return {
    label: 'High / Active',
    colorClass: 'border-rose-500/40 bg-rose-500/15 text-rose-300'
  };
}

function publishTelemetryToParent(metrics) {
  if (typeof window === 'undefined' || window.parent === window) return;
  try {
    window.parent.postMessage(
      {
        type: 'pulse-studio:telemetry',
        bpm: metrics.bpm,
        instantBpm: metrics.instantBpm,
        sqi: metrics.confidence,
        method: metrics.activeMethod ? metrics.activeMethod.toUpperCase() : 'AUTO',
        trackingState: metrics.trackingState,
        hrvRmssdMs: metrics.hrvRmssdMs,
        hrvSdnnMs: metrics.hrvSdnnMs,
        meanIbiMs: metrics.meanIbiMs
      },
      window.location.origin
    );
  } catch {
    // Ignore cross-origin postMessage restrictions if embedded elsewhere
  }
}

export default function App() {
  const workerRef = useRef(null);
  const neuralRunnerRef = useRef(new NeuralRppgRunner());
  const sessionStartRef = useRef(null);
  const lastLogRef = useRef(0);
  const latestBpmRef = useRef(null);

  const [sourceMode, setSourceMode] = useState('camera');
  const [algMode, setAlgMode] = useState('auto');
  const [metrics, setMetrics] = useState(INITIAL_METRICS);
  const [showRawGreen, setShowRawGreen] = useState(false);
  const [showTips, setShowTips] = useState(false);
  const [historyRows, setHistoryRows] = useState([]);
  const [neuralStatus, setNeuralStatus] = useState({
    loaded: false,
    backend: 'none',
    runtimeLabel: 'WebGPU',
    modelName: '',
    width: 72,
    height: 72,
    error: ''
  });

  useEffect(() => {
    probeNeuralRuntime().then((cap) => {
      setNeuralStatus((prev) => ({
        ...prev,
        runtimeLabel: cap.label
      }));
    });
  }, []);

  useEffect(() => {
    const worker = new Worker(new URL('./workers/rppg.worker.js', import.meta.url), {
      type: 'module'
    });
    workerRef.current = worker;

    worker.onmessage = (event) => {
      if (event.data?.type !== 'metrics') return;
      const m = event.data.metrics;
      latestBpmRef.current = m.bpm;
      setMetrics(m);
      publishTelemetryToParent(m);

      const now = Date.now();
      if (m.bpm !== null && now - lastLogRef.current >= 1000) {
        if (sessionStartRef.current === null) sessionStartRef.current = now;
        lastLogRef.current = now;
        setHistoryRows((prev) => [
          ...prev.slice(-1199),
          {
            timestampMs: now,
            elapsedSec: Math.round((now - sessionStartRef.current) / 100) / 10,
            bpm: m.bpm,
            instantBpm: m.instantBpm,
            confidence: m.confidence,
            fps: m.fps,
            activeMethod: m.activeMethod,
            hrvRmssdMs: m.hrvRmssdMs
          }
        ]);
      }
    };

    const runner = neuralRunnerRef.current;
    return () => {
      worker.terminate();
      workerRef.current = null;
      runner.dispose().catch(() => null);
    };
  }, []);

  const handleFrameSample = useCallback((sample) => {
    workerRef.current?.postMessage({ type: 'frame', sample });
  }, []);

  const handleNeuralCrop = useCallback((imageData, timestampMs) => {
    const runner = neuralRunnerRef.current;
    if (!runner.isLoaded()) return;
    runner
      .pushCropImageData(imageData, timestampMs, latestBpmRef.current)
      .then((estimate) => {
        if (estimate) {
          workerRef.current?.postMessage({ type: 'setNeuralEstimate', estimate });
        }
      })
      .catch(() => null);
  }, []);

  const handleLoadNeuralModel = useCallback(async (file) => {
    try {
      setNeuralStatus((prev) => ({ ...prev, error: '' }));
      const spec = await neuralRunnerRef.current.loadFromFile(file);
      if (spec) {
        setNeuralStatus((prev) => ({
          ...prev,
          loaded: true,
          backend: spec.backend,
          modelName: spec.modelName,
          width: spec.width,
          height: spec.height,
          error: ''
        }));
      }
    } catch (err) {
      setNeuralStatus((prev) => ({
        ...prev,
        loaded: false,
        error: err instanceof Error ? err.message : 'Failed to load ONNX model'
      }));
    }
  }, []);

  const handleModeChange = (mode) => {
    setAlgMode(mode);
    workerRef.current?.postMessage({ type: 'setMode', mode });
  };

  const handleResetSession = useCallback(() => {
    sessionStartRef.current = null;
    lastLogRef.current = 0;
    latestBpmRef.current = null;
    neuralRunnerRef.current.reset();
    setHistoryRows([]);
    setMetrics(INITIAL_METRICS);
    publishTelemetryToParent(INITIAL_METRICS);
    workerRef.current?.postMessage({ type: 'reset' });
  }, []);

  const handleExportCsv = () => {
    if (historyRows.length === 0) return;
    const rows = historyRows
      .map(
        (r) =>
          `${r.timestampMs},${r.elapsedSec},${r.bpm ?? ''},${r.instantBpm ?? ''},${r.confidence},${r.fps},${r.activeMethod},${r.hrvRmssdMs ?? ''}`
      )
      .join('\n');
    const blob = new Blob(
      [`timestamp_ms,elapsed_sec,bpm,instant_bpm,confidence_sqi,fps,active_method,hrv_rmssd_ms\n${rows}`],
      { type: 'text/csv;charset=utf-8;' }
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `pulse-rppg-${new Date().toISOString().slice(0, 19).replace(/:/g, '-')}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const zone = useMemo(() => classifyBpm(metrics.bpm), [metrics.bpm]);
  const beatDuration =
    metrics.bpm && metrics.bpm >= 40 && metrics.bpm <= 210 ? `${(60 / metrics.bpm).toFixed(3)}s` : '1.4s';
  const sqiBarColor =
    metrics.confidence >= 65 ? 'bg-emerald-400' : metrics.confidence >= 40 ? 'bg-amber-400' : 'bg-rose-400';

  const visibleMethods = neuralStatus.loaded
    ? ['pos', 'chrom', 'omit', 'lgi', 'jade_ica', 'pca', 'green', 'neural']
    : ['pos', 'chrom', 'omit', 'lgi', 'jade_ica', 'pca', 'green'];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-emerald-950/35 via-slate-950 to-slate-950" />

      <div className="relative mx-auto flex max-w-7xl flex-col gap-5 px-4 py-4 sm:px-6 lg:py-6">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-400 to-teal-600 text-slate-950 shadow-lg shadow-emerald-500/20">
              <Heart className="h-5 w-5 fill-current" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-white sm:text-xl">
                Pulse Studio <span className="text-emerald-400">rPPG v2</span>
              </h1>
              <p className="text-xs text-slate-400">
                sRGB-Linear Multi-ROI · POS · Sliding CHROM · OMIT · LGI · JADE ICA · Kalman &amp; WebGPU ONNX
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowTips((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800"
            >
              <HelpCircle className="h-3.5 w-3.5 text-sky-400" />
              Accuracy Guide
            </button>
            <button
              type="button"
              onClick={handleExportCsv}
              disabled={historyRows.length === 0}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Download className="h-3.5 w-3.5 text-emerald-400" />
              Export CSV ({historyRows.length})
            </button>
            <button
              type="button"
              onClick={handleResetSession}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset
            </button>
          </div>
        </header>

        {neuralStatus.error && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
            ONNX Model Error: {neuralStatus.error}
          </div>
        )}

        {showTips && (
          <section className="rounded-2xl border border-sky-500/30 bg-slate-900/90 p-4 text-xs text-slate-300 shadow-xl">
            <div className="mb-2 flex items-center justify-between">
              <h2 className="flex items-center gap-1.5 text-sm font-semibold text-white">
                <ScanFace className="h-4 w-4 text-sky-400" />
                Tips for Maximum Camera rPPG &amp; HRV Precision
              </h2>
              <button
                type="button"
                onClick={() => setShowTips(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl bg-slate-950/70 p-3">
                <p className="font-semibold text-emerald-300">1. Even Front Lighting</p>
                <p className="mt-1 text-slate-400">
                  Face soft diffuse light. YCbCr skin segmentation &amp; 3×2 sub-patch filtering reject glare and hair.
                </p>
              </div>
              <div className="rounded-xl bg-slate-950/70 p-3">
                <p className="font-semibold text-sky-300">2. Stabilize Camera</p>
                <p className="mt-1 text-slate-400">
                  Prop your laptop/phone steady. MediaPipe tracks Forehead + Left/Right Cheek simultaneously at full
                  resolution.
                </p>
              </div>
              <div className="rounded-xl bg-slate-950/70 p-3">
                <p className="font-semibold text-violet-300">3. Lock Exposure if Available</p>
                <p className="mt-1 text-slate-400">
                  Tap <strong className="text-slate-200">AE Lock</strong> when supported, or load an EfficientPhys/PhysNet{' '}
                  <code>.onnx</code> model via WebGPU.
                </p>
              </div>
              <div className="rounded-xl bg-slate-950/70 p-3">
                <p className="font-semibold text-rose-300">4. Wait 30–60s for HRV</p>
                <p className="mt-1 text-slate-400">
                  BPM locks in 5s via Kalman tracking; HRV (RMSSD/SDNN) refines across a 60s rolling 240 Hz cubic
                  waveform.
                </p>
              </div>
            </div>
          </section>
        )}

        <div className="grid gap-5 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <CameraFeed
              sourceMode={sourceMode}
              onSourceModeChange={setSourceMode}
              onFrameSample={handleFrameSample}
              onNeuralCrop={handleNeuralCrop}
              onLoadNeuralModel={handleLoadNeuralModel}
              neuralStatus={neuralStatus}
              onResetSession={handleResetSession}
              trackingState={metrics.trackingState}
              roiQualities={metrics.roiQualities}
              bufferProgress={metrics.bufferProgress}
              statusMessage={metrics.statusMessage}
            />
          </div>

          <div className="flex flex-col gap-4 lg:col-span-6">
            <div className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-5 backdrop-blur">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="flex items-center gap-4">
                  <div
                    style={{ animationDuration: beatDuration }}
                    className={`flex h-20 w-20 shrink-0 items-center justify-center rounded-full border-2 ${
                      metrics.bpm === null
                        ? 'border-slate-700 bg-slate-800/60 text-slate-500'
                        : 'animate-cardiac-beat border-rose-500/70 bg-rose-500/15 text-rose-400 shadow-lg shadow-rose-500/20'
                    }`}
                  >
                    <Heart className="h-9 w-9 fill-current" />
                  </div>
                  <div>
                    <div className="flex items-baseline gap-2">
                      <span className="text-5xl font-bold tracking-tight text-white tabular-nums sm:text-6xl">
                        {metrics.bpm ?? '--'}
                      </span>
                      <span className="text-sm font-semibold uppercase tracking-wider text-slate-400">BPM</span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-2">
                      <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${zone.colorClass}`}>
                        {zone.label}
                      </span>
                      <span className="text-xs text-slate-400 tabular-nums">
                        Instant: {metrics.instantBpm ?? '--'} BPM · {metrics.fps > 0 ? `${metrics.fps} FPS` : '-- FPS'}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="min-w-[135px] flex-1 rounded-xl border border-slate-800 bg-slate-950/70 p-3 sm:max-w-[190px]">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-400">Signal Quality</span>
                    <span className="font-bold text-white tabular-nums">{metrics.confidence}%</span>
                  </div>
                  <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      style={{ width: `${metrics.confidence}%` }}
                      className={`h-full rounded-full transition-all duration-300 ${sqiBarColor}`}
                    />
                  </div>
                  <div className="mt-2 flex items-center justify-between text-[11px] text-slate-400 tabular-nums">
                    <span>Window: {metrics.windowSeconds}s</span>
                    <span className="uppercase text-emerald-400">{metrics.activeMethod.replace('_', ' ')}</span>
                  </div>
                </div>
              </div>

              {metrics.bufferProgress < 1 && (
                <div className="mt-4">
                  <div className="mb-1 flex justify-between text-[11px] text-slate-400">
                    <span>Warming 5s pulse window...</span>
                    <span className="tabular-nums">{Math.round(metrics.bufferProgress * 100)}%</span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      style={{ width: `${metrics.bufferProgress * 100}%` }}
                      className="h-full rounded-full bg-sky-400 transition-all duration-200"
                    />
                  </div>
                </div>
              )}
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-slate-800/80 bg-slate-900/70 p-3">
                <div className="flex items-center gap-1.5 text-xs text-slate-400">
                  <Activity className="h-3.5 w-3.5 text-emerald-400" />
                  HRV (RMSSD)
                </div>
                <p className="mt-1 text-xl font-bold text-white tabular-nums">
                  {metrics.hrvRmssdMs === null ? '--' : `${metrics.hrvRmssdMs} ms`}
                </p>
                <p className="text-[11px] text-slate-500 tabular-nums">
                  SDNN: {metrics.hrvSdnnMs === null ? '--' : `${metrics.hrvSdnnMs} ms`}
                </p>
              </div>

              <div className="rounded-xl border border-slate-800/80 bg-slate-900/70 p-3">
                <div className="flex items-center gap-1.5 text-xs text-slate-400">
                  <Waves className="h-3.5 w-3.5 text-sky-400" />
                  Mean IBI
                </div>
                <p className="mt-1 text-xl font-bold text-white tabular-nums">
                  {metrics.meanIbiMs === null ? '--' : `${metrics.meanIbiMs} ms`}
                </p>
                <p className="text-[11px] text-slate-500 tabular-nums">
                  240Hz ({metrics.hrvWindowSeconds || 0}s buf)
                </p>
              </div>

              <div className="rounded-xl border border-slate-800/80 bg-slate-900/70 p-3">
                <div className="flex items-center gap-1.5 text-xs text-slate-400">
                  <BarChart3 className="h-3.5 w-3.5 text-violet-400" />
                  Session Avg
                </div>
                <p className="mt-1 text-xl font-bold text-white tabular-nums">
                  {metrics.sessionMeanBpm === null ? '--' : `${metrics.sessionMeanBpm} BPM`}
                </p>
                <p className="text-[11px] text-slate-500 tabular-nums">
                  Min {metrics.sessionMinBpm ?? '--'} · Max {metrics.sessionMaxBpm ?? '--'}
                </p>
              </div>

              <div className="rounded-xl border border-slate-800/80 bg-slate-900/70 p-3">
                <div className="flex items-center gap-1.5 text-xs text-slate-400">
                  <ScanFace className="h-3.5 w-3.5 text-amber-400" />
                  ROI Skin Lock
                </div>
                <p className="mt-1 text-xl font-bold text-white tabular-nums">
                  {Math.max(
                    metrics.roiQualities.forehead,
                    metrics.roiQualities.leftCheek,
                    metrics.roiQualities.rightCheek
                  )}
                  %
                </p>
                <p className="text-[11px] text-slate-500 tabular-nums">
                  FH {metrics.roiQualities.forehead} · LC {metrics.roiQualities.leftCheek} · RC{' '}
                  {metrics.roiQualities.rightCheek}
                </p>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-4 backdrop-blur">
              <div className="mb-2.5 flex flex-col gap-0.5 sm:flex-row sm:items-center sm:justify-between sm:gap-2">
                <h3 className="shrink-0 text-xs font-semibold uppercase tracking-wider text-slate-300">
                  rPPG Algorithm Engine
                </h3>
                <span className="text-[11px] text-slate-400">
                  {ALGORITHMS.find((a) => a.id === algMode)?.desc}
                </span>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {ALGORITHMS.filter((a) => a.id !== 'neural' || neuralStatus.loaded).map((alg) => (
                  <button
                    key={alg.id}
                    type="button"
                    onClick={() => handleModeChange(alg.id)}
                    className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                      algMode === alg.id
                        ? 'bg-emerald-500 text-slate-950 shadow-sm shadow-emerald-500/30'
                        : 'border border-slate-700/80 bg-slate-950/60 text-slate-300 hover:border-slate-500 hover:text-white'
                    }`}
                  >
                    {alg.label}
                  </button>
                ))}
              </div>

              <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {visibleMethods.map((key) => {
                  const est = metrics.methodEstimates[key] || { bpm: null, sqi: 0 };
                  const isActive = metrics.activeMethod === key;
                  return (
                    <div
                      key={key}
                      className={`rounded-lg border px-2.5 py-2 text-xs ${
                        isActive ? 'border-emerald-500/50 bg-emerald-500/10' : 'border-slate-800 bg-slate-950/60'
                      }`}
                    >
                      <div className="flex items-center justify-between text-[11px] text-slate-400">
                        <span className="font-semibold uppercase">{key.replace('_', ' ')}</span>
                        <span className="tabular-nums">{est.sqi}%</span>
                      </div>
                      <p className="mt-0.5 font-bold text-slate-100 tabular-nums">
                        {est.bpm === null ? '--' : `${est.bpm}`}{' '}
                        <span className="text-[10px] font-normal text-slate-400">bpm</span>
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </div>

        <div className="grid gap-5 lg:grid-cols-2">
          <WaveformChart
            waveform={metrics.waveform}
            rawGreenWaveform={metrics.rawGreenWaveform}
            showRawGreen={showRawGreen}
            onToggleRaw={() => setShowRawGreen((v) => !v)}
            locked={metrics.trackingState === 'locked'}
          />
          <SpectrumChart spectrum={metrics.spectrum} bpm={metrics.bpm} confidence={metrics.confidence} />
        </div>

        <footer className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800/60 bg-slate-900/40 px-4 py-3 text-xs text-slate-400">
          <p className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
            <span>
              <strong>Research &amp; Wellness Notice:</strong> Camera-based rPPG estimates pulse rate from facial optical
              reflections and is not a certified medical device. Do not use for clinical diagnosis.
            </span>
          </p>
          <span className="text-[11px] text-slate-500">
            All video processing &amp; ONNX inference run 100% locally in your browser — no frames leave your device.
          </span>
        </footer>
      </div>
    </div>
  );
}
