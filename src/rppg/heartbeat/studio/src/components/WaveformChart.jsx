import { useEffect, useRef } from 'react';

export default function WaveformChart({
  waveform,
  rawGreenWaveform,
  showRawGreen,
  onToggleRaw,
  locked
}) {
  const canvasRef = useRef(null);
  const data = showRawGreen ? rawGreenWaveform : waveform;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(200, Math.floor(rect.width));
    const h = Math.max(100, Math.floor(rect.height));

    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.save();
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, w, h);

    ctx.strokeStyle = 'rgba(148, 163, 184, 0.08)';
    ctx.lineWidth = 1;
    for (let i = 1; i < 4; i += 1) {
      const y = (i * h) / 4;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }
    for (let i = 1; i < 6; i += 1) {
      const x = (i * w) / 6;
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, h);
      ctx.stroke();
    }

    if (data.length < 2) {
      ctx.fillStyle = 'rgba(148, 163, 184, 0.55)';
      ctx.font = '12px Inter, sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Waiting for facial pulse buffer (~5s)...', w / 2, h / 2);
      ctx.restore();
      return;
    }

    let min = Infinity;
    let max = -Infinity;
    for (const v of data) {
      if (v < min) min = v;
      if (v > max) max = v;
    }
    const span = Math.max(0.5, max - min);
    const plotH = h - 24;
    const stroke = showRawGreen ? '#38bdf8' : locked ? '#34d399' : '#fbbf24';

    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(
      0,
      showRawGreen
        ? 'rgba(56, 189, 248, 0.28)'
        : locked
          ? 'rgba(52, 211, 153, 0.28)'
          : 'rgba(251, 191, 36, 0.2)'
    );
    grad.addColorStop(1, 'rgba(6, 11, 20, 0)');

    ctx.beginPath();
    for (let i = 0; i < data.length; i += 1) {
      const x = (i / (data.length - 1)) * w;
      const norm = (data[i] - min) / span;
      const y = h - 12 - norm * plotH;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }

    ctx.strokeStyle = stroke;
    ctx.lineWidth = 2.2;
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    ctx.stroke();

    ctx.lineTo(w, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    ctx.restore();
  }, [data, locked, showRawGreen]);

  return (
    <div className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-4 backdrop-blur">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">
            {showRawGreen ? 'Raw Linear Green Signal' : 'Fused Multi-ROI Blood Volume Pulse (BVP)'}
          </h3>
          <p className="text-xs text-slate-400">
            {showRawGreen
              ? 'Z-normalized sRGB-linearized green intensity (6s window)'
              : 'Signal-fused 0.7–3.5 Hz zero-phase Butterworth BVP (6s window)'}
          </p>
        </div>
        <button
          type="button"
          onClick={onToggleRaw}
          className="rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1 text-xs font-medium text-slate-200 transition hover:border-slate-500 hover:bg-slate-700"
        >
          {showRawGreen ? 'Show Fused BVP' : 'Show Raw Green'}
        </button>
      </div>
      <div className="h-36 w-full">
        <canvas ref={canvasRef} className="h-full w-full" />
      </div>
    </div>
  );
}
