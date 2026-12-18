import { useEffect, useRef } from 'react';

export default function SpectrumChart({ spectrum, bpm, confidence }) {
  const canvasRef = useRef(null);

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

    const padX = 10;
    const padTop = 14;
    const plotW = w - padX * 2;
    const plotH = h - padTop - 22;
    const ticks = [50, 75, 100, 125, 150, 175, 200];

    ctx.font = '10px Inter, sans-serif';
    ctx.textAlign = 'center';
    for (const tick of ticks) {
      const x = padX + ((tick - 42) / 168) * plotW;
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.1)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x, padTop);
      ctx.lineTo(x, padTop + plotH);
      ctx.stroke();
      ctx.fillStyle = 'rgba(148, 163, 184, 0.7)';
      ctx.fillText(`${tick}`, x, h - 6);
    }

    if (spectrum.length < 2) {
      ctx.fillStyle = 'rgba(148, 163, 184, 0.55)';
      ctx.font = '12px Inter, sans-serif';
      ctx.fillText('Welch + harmonic-comb FFT populates after 5 seconds', w / 2, padTop + plotH / 2);
      ctx.restore();
      return;
    }

    const grad = ctx.createLinearGradient(0, padTop, 0, padTop + plotH);
    grad.addColorStop(0, 'rgba(244, 63, 94, 0.4)');
    grad.addColorStop(1, 'rgba(244, 63, 94, 0.02)');

    ctx.beginPath();
    for (let i = 0; i < spectrum.length; i += 1) {
      const pt = spectrum[i];
      const x = padX + ((pt.bpm - 42) / 168) * plotW;
      const y = padTop + (1 - Math.max(0, Math.min(1, pt.power))) * plotH;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }

    ctx.strokeStyle = '#fb7185';
    ctx.lineWidth = 2;
    ctx.lineJoin = 'round';
    ctx.stroke();

    ctx.lineTo(padX + plotW, padTop + plotH);
    ctx.lineTo(padX, padTop + plotH);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    if (bpm !== null && bpm >= 42 && bpm <= 210) {
      const peakX = padX + ((bpm - 42) / 168) * plotW;
      ctx.strokeStyle = '#34d399';
      ctx.lineWidth = 1.6;
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(peakX, padTop);
      ctx.lineTo(peakX, padTop + plotH);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = '#34d399';
      ctx.font = 'bold 11px Inter, sans-serif';
      const labelX = Math.max(36, Math.min(w - 36, peakX));
      ctx.fillText(`${bpm} BPM`, labelX, 11);
    }

    ctx.restore();
  }, [bpm, confidence, spectrum]);

  return (
    <div className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-4 backdrop-blur">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">Frequency Confidence Spectrum (42–210 BPM)</h3>
          <p className="text-xs text-slate-400">4096-pt Welch PSD + harmonic comb scoring &amp; Kalman tracking</p>
        </div>
        <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs font-medium text-slate-300 tabular-nums">
          SQI {confidence}%
        </span>
      </div>
      <div className="h-36 w-full">
        <canvas ref={canvasRef} className="h-full w-full" />
      </div>
    </div>
  );
}
