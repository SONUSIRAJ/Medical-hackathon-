import { analyzeCardiacSpectrum } from '../../../fft.js';
import { bandpassZeroPhase, zScoreNormalize } from '../../../filters.js';

/**
 * Probes browser WebGPU capability for onnxruntime-web acceleration.
 */
export async function probeNeuralRuntime() {
  try {
    if (typeof navigator !== 'undefined' && navigator.gpu) {
      const adapter = await navigator.gpu.requestAdapter();
      if (adapter) {
        return { backend: 'webgpu', supported: true, label: 'WebGPU Ready' };
      }
    }
  } catch {
    // Fall back to WASM probe below
  }
  const hasWasm = typeof WebAssembly === 'object';
  return {
    backend: hasWasm ? 'wasm' : 'none',
    supported: hasWasm,
    label: hasWasm ? 'WASM Ready' : 'Unavailable'
  };
}

/**
 * Optional client-side neural rPPG inference runner (EfficientPhys / PhysNet ONNX)
 * powered by onnxruntime-web/webgpu with automatic WASM fallback.
 */
export class NeuralRppgRunner {
  constructor() {
    this.ort = null;
    this.session = null;
    this.backend = 'none';
    this.modelName = '';
    this.layout = 'NCTHW'; // NCTHW | NTHWC | NTCHW | TCHW
    this.seqLen = 10;
    this.height = 72;
    this.width = 72;
    this.frameBuffer = [];
    this.timestamps = [];
    this.bvpTrace = [];
    this.busy = false;
  }

  isLoaded() {
    return Boolean(this.session);
  }

  reset() {
    this.frameBuffer = [];
    this.timestamps = [];
    this.bvpTrace = [];
  }

  async dispose() {
    this.reset();
    if (this.session && typeof this.session.release === 'function') {
      try {
        await this.session.release();
      } catch {
        // Ignore release errors
      }
    }
    this.session = null;
    this.modelName = '';
  }

  async loadFromFile(file) {
    if (!file) return null;
    const buffer = await file.arrayBuffer();
    return this.loadFromBytes(new Uint8Array(buffer), file.name);
  }

  async loadFromBytes(modelBytes, modelName = 'custom-rppg.onnx') {
    await this.dispose();
    const ort = await import('onnxruntime-web/webgpu');
    ort.env.wasm.wasmPaths = new URL('./ort/', window.location.href).href;
    this.ort = ort;

    const cap = await probeNeuralRuntime();
    const providers = cap.backend === 'webgpu' ? ['webgpu', 'wasm'] : ['wasm'];

    let session;
    try {
      session = await ort.InferenceSession.create(modelBytes, {
        executionProviders: providers
      });
      this.backend = cap.backend;
    } catch {
      session = await ort.InferenceSession.create(modelBytes, {
        executionProviders: ['wasm']
      });
      this.backend = 'wasm';
    }

    this.session = session;
    this.modelName = modelName;
    this._inferInputSpec();
    return {
      modelName: this.modelName,
      backend: this.backend,
      seqLen: this.seqLen,
      height: this.height,
      width: this.width,
      layout: this.layout
    };
  }

  _inferInputSpec() {
    const inputName = this.session.inputNames?.[0];
    const meta = inputName ? this.session.inputMetadata?.[inputName] : null;
    const dims = Array.isArray(meta?.dimensions) ? meta.dimensions : [];

    // Infer shape heuristically across common rPPG exports (PhysNet, EfficientPhys)
    if (dims.length === 5) {
      if (dims[1] === 3) {
        this.layout = 'NCTHW';
        this.seqLen = Number.isFinite(dims[2]) && dims[2] > 1 ? dims[2] : 32;
        this.height = Number.isFinite(dims[3]) && dims[3] >= 32 ? dims[3] : 72;
        this.width = Number.isFinite(dims[4]) && dims[4] >= 32 ? dims[4] : 72;
      } else if (dims[4] === 3) {
        this.layout = 'NTHWC';
        this.seqLen = Number.isFinite(dims[1]) && dims[1] > 1 ? dims[1] : 10;
        this.height = Number.isFinite(dims[2]) && dims[2] >= 32 ? dims[2] : 72;
        this.width = Number.isFinite(dims[3]) && dims[3] >= 32 ? dims[3] : 72;
      } else {
        this.layout = 'NTCHW';
        this.seqLen = Number.isFinite(dims[1]) && dims[1] > 1 ? dims[1] : 10;
        this.height = Number.isFinite(dims[3]) && dims[3] >= 32 ? dims[3] : 72;
        this.width = Number.isFinite(dims[4]) && dims[4] >= 32 ? dims[4] : 72;
      }
    } else if (dims.length === 4) {
      this.layout = 'TCHW';
      this.seqLen = Number.isFinite(dims[0]) && dims[0] > 1 ? dims[0] : 10;
      this.height = Number.isFinite(dims[2]) && dims[2] >= 32 ? dims[2] : 72;
      this.width = Number.isFinite(dims[3]) && dims[3] >= 32 ? dims[3] : 72;
    }
  }

  /**
   * Accepts an ImageData already cropped/scaled to (width x height) face region.
   * Returns an updated spectral estimate whenever a model batch completes.
   */
  async pushCropImageData(imageData, timestampMs, priorBpm = null) {
    if (!this.session || !this.ort || this.busy) return null;

    this.frameBuffer.push(imageData.data);
    this.timestamps.push(timestampMs);
    const maxKeep = Math.max(this.seqLen, 360);
    if (this.frameBuffer.length > maxKeep) {
      this.frameBuffer.shift();
      this.timestamps.shift();
    }

    if (this.frameBuffer.length < this.seqLen) return null;

    this.busy = true;
    try {
      const T = this.seqLen;
      const H = this.height;
      const W = this.width;
      const slice = this.frameBuffer.slice(-T);
      const data = new Float32Array(T * 3 * H * W);
      const hw = H * W;

      for (let t = 0; t < T; t += 1) {
        const rgba = slice[t];
        for (let y = 0; y < H; y += 1) {
          for (let x = 0; x < W; x += 1) {
            const px = (y * W + x) * 4;
            const r = (rgba[px] / 255 - 0.5) / 0.5;
            const g = (rgba[px + 1] / 255 - 0.5) / 0.5;
            const b = (rgba[px + 2] / 255 - 0.5) / 0.5;

            if (this.layout === 'NCTHW') {
              data[0 * T * hw + t * hw + y * W + x] = r;
              data[1 * T * hw + t * hw + y * W + x] = g;
              data[2 * T * hw + t * hw + y * W + x] = b;
            } else if (this.layout === 'NTHWC') {
              const base = (t * hw + y * W + x) * 3;
              data[base] = r;
              data[base + 1] = g;
              data[base + 2] = b;
            } else {
              // NTCHW or TCHW
              const base = t * 3 * hw + y * W + x;
              data[base] = r;
              data[base + hw] = g;
              data[base + 2 * hw] = b;
            }
          }
        }
      }

      const shape =
        this.layout === 'NCTHW'
          ? [1, 3, T, H, W]
          : this.layout === 'NTHWC'
            ? [1, T, H, W, 3]
            : this.layout === 'TCHW'
              ? [T, 3, H, W]
              : [1, T, 3, H, W];

      const inputName = this.session.inputNames[0];
      const tensor = new this.ort.Tensor('float32', data, shape);
      const results = await this.session.run({ [inputName]: tensor });
      const outTensor = results[this.session.outputNames[0]];
      const vals = outTensor?.data;

      if (vals && vals.length > 0) {
        const lastVal = Number(vals[vals.length - 1]);
        if (Number.isFinite(lastVal)) {
          this.bvpTrace.push(lastVal);
          if (this.bvpTrace.length > 360) this.bvpTrace.shift();
        }
      }

      if (this.bvpTrace.length < 45) return null;
      const spanSec = (this.timestamps[this.timestamps.length - 1] - this.timestamps[0]) / 1000;
      const fs = spanSec > 0.5 ? (this.timestamps.length - 1) / spanSec : 30;
      const filtered = bandpassZeroPhase(Float64Array.from(this.bvpTrace), fs, 0.7, 3.5);
      const signal = zScoreNormalize(filtered);
      const spectral = analyzeCardiacSpectrum(signal, fs, 4096, priorBpm);

      return { algorithm: 'neural', signal, spectral };
    } finally {
      this.busy = false;
    }
  }
}
