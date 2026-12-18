import { RppgEngine } from '../../../rppgEngine.js';

const engine = new RppgEngine();
let lastEmitMs = 0;

self.onmessage = (event) => {
  const msg = event.data;
  if (!msg) return;

  if (msg.type === 'reset') {
    engine.reset();
    lastEmitMs = 0;
    self.postMessage({ type: 'metrics', metrics: engine.computeMetrics() });
  } else if (msg.type === 'setMode') {
    engine.setMode(msg.mode);
    self.postMessage({ type: 'metrics', metrics: engine.computeMetrics() });
  } else if (msg.type === 'setNeuralEstimate') {
    engine.setNeuralEstimate(msg.estimate);
  } else if (msg.type === 'frame') {
    engine.pushFrame(msg.sample);
    const nowMs = msg.sample.timestampMs;
    if (msg.forceEmit || nowMs - lastEmitMs >= 320 || lastEmitMs === 0) {
      lastEmitMs = nowMs;
      self.postMessage({ type: 'metrics', metrics: engine.computeMetrics() });
    }
  }
};
