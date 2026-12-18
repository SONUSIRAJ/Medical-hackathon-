/**
 * Camera Device Selection & Static-Placeholder Diagnostics for Pulse Studio.
 * Prevents virtual/disconnected cameras (e.g., Camo without a paired phone,
 * OBS Virtual Camera) and Windows Hello IR sensors from hijacking the default
 * physical RGB webcam, and detects static grey/covered frames.
 */

const VIRTUAL_CAMERA_RE =
  /\b(camo|virtual|obs|snap\s*camera|manycam|xsplit|ivcam|iriun|droidcam|epoccam|ndi|mmhmm|youcam|nvidia\s*broadcast)\b/i;

const INFRARED_CAMERA_RE = /\b(ir|infrared|depth|hello)\b/i;

const FRONT_RGB_CAMERA_RE =
  /\b(integrated|webcam|user|front|facetime|hd|truevision|chicony|realtek|sunplus|bison|acer|lenovo|dell|hp|usb)\b/i;

const REAR_CAMERA_RE = /\b(rear|back|environment)\b/i;

/**
 * Returns true if the camera label belongs to a virtual/phone-bridge camera.
 */
export function isVirtualCameraLabel(label) {
  return VIRTUAL_CAMERA_RE.test(String(label || ''));
}

/**
 * Returns true if the camera label appears to be an IR/depth sensor rather than RGB.
 */
export function isInfraredCameraLabel(label) {
  return INFRARED_CAMERA_RE.test(String(label || ''));
}

/**
 * Selects the best physical RGB camera device matching the requested facing mode.
 * Returns null if device labels are unavailable (before permission) or only virtual cameras exist.
 */
export function pickPreferredPhysicalCamera(devices, preferredFacing = 'user') {
  if (!Array.isArray(devices) || devices.length === 0) return null;
  if (!devices.some((d) => Boolean(d?.label))) return null;

  const usable = devices.filter((d) => Boolean(d?.deviceId));
  const nonVirtual = usable.filter((d) => !isVirtualCameraLabel(d.label));
  if (nonVirtual.length === 0) return null;

  const rgbCameras = nonVirtual.filter((d) => !isInfraredCameraLabel(d.label));
  const pool = rgbCameras.length > 0 ? rgbCameras : nonVirtual;

  if (preferredFacing === 'environment') {
    return pool.find((d) => REAR_CAMERA_RE.test(d.label)) || pool[0];
  }

  const frontNonRear = pool.filter((d) => !REAR_CAMERA_RE.test(d.label));
  const candidates = frontNonRear.length > 0 ? frontNonRear : pool;
  return candidates.find((d) => FRONT_RGB_CAMERA_RE.test(d.label)) || candidates[0];
}

/**
 * Samples an 8x8 grid of pixels from detectCanvas ImageData to detect whether
 * a live stream is stuck on a static monochrome placeholder (such as disconnected Camo)
 * or a covered/black lens.
 */
export function analyzeFrameSignal(imageData, prevSamples = null) {
  if (!imageData?.data || !imageData.width || !imageData.height) {
    return {
      isMonochromeStatic: false,
      isCoveredDark: false,
      isStaticPlaceholder: false,
      meanLuma: 0,
      maxChroma: 0,
      meanFrameDiff: 255,
      samples: prevSamples
    };
  }

  const { width, height, data } = imageData;
  const GRID = 8;
  const count = GRID * GRID;
  const samples = new Uint8Array(count * 3);

  let lumaSum = 0;
  let lumaSqSum = 0;
  let maxChroma = 0;
  let diffSum = 0;
  let outIdx = 0;

  for (let gy = 0; gy < GRID; gy += 1) {
    const y = Math.min(height - 1, Math.floor(((gy + 0.5) * height) / GRID));
    for (let gx = 0; gx < GRID; gx += 1) {
      const x = Math.min(width - 1, Math.floor(((gx + 0.5) * width) / GRID));
      const p = (y * width + x) * 4;
      const r = data[p];
      const g = data[p + 1];
      const b = data[p + 2];

      const luma = 0.299 * r + 0.587 * g + 0.114 * b;
      lumaSum += luma;
      lumaSqSum += luma * luma;

      const chroma = Math.max(r, g, b) - Math.min(r, g, b);
      if (chroma > maxChroma) maxChroma = chroma;

      if (prevSamples && prevSamples.length === count * 3) {
        diffSum +=
          (Math.abs(r - prevSamples[outIdx]) +
            Math.abs(g - prevSamples[outIdx + 1]) +
            Math.abs(b - prevSamples[outIdx + 2])) /
          3;
      }

      samples[outIdx] = r;
      samples[outIdx + 1] = g;
      samples[outIdx + 2] = b;
      outIdx += 3;
    }
  }

  const meanLuma = lumaSum / count;
  const lumaVar = Math.max(0, lumaSqSum / count - meanLuma * meanLuma);
  const lumaStd = Math.sqrt(lumaVar);
  const meanFrameDiff = prevSamples && prevSamples.length === count * 3 ? diffSum / count : 255;

  const isMonochromeStatic = maxChroma <= 6 && meanFrameDiff < 0.7;
  const isCoveredDark = meanLuma < 14 && lumaStd < 10 && meanFrameDiff < 1.2;

  return {
    isMonochromeStatic,
    isCoveredDark,
    isStaticPlaceholder: isMonochromeStatic || isCoveredDark,
    meanLuma,
    maxChroma,
    meanFrameDiff,
    samples
  };
}
