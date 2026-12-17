/**
 * Multi-ROI Facial Polygon Extraction (Forehead, Left Cheek, Right Cheek)
 * with exact IEC 61966-2-1 sRGB EOTF linearization, full-pixel (stride=1)
 * averaging, BT.601 YCbCr skin segmentation, and 3x2 sub-patch outlier rejection.
 */

export const FOREHEAD_INDICES = [10, 338, 297, 299, 337, 151, 108, 69, 67, 109];
export const RIGHT_CHEEK_INDICES = [117, 118, 101, 36, 205, 187, 123];
export const LEFT_CHEEK_INDICES = [346, 347, 330, 266, 425, 411, 352];

const RIGHT_EYE_OUTER = 33;
const LEFT_EYE_OUTER = 263;

// Precomputed 8-bit sRGB -> Linear RGB lookup table scaled to [0, 255]
const SRGB_TO_LINEAR_LUT = (() => {
  const lut = new Float64Array(256);
  for (let i = 0; i < 256; i += 1) {
    const u = i / 255;
    const lin = u <= 0.04045 ? u / 12.92 : Math.pow((u + 0.055) / 1.055, 2.4);
    lut[i] = lin * 255;
  }
  return lut;
})();

export function srgbToLinear255(channel) {
  const idx = Math.max(0, Math.min(255, Math.round(channel)));
  return SRGB_TO_LINEAR_LUT[idx];
}

function isYCbCrSkin(r, g, b) {
  const cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b;
  const cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b;
  return cb >= 70 && cb <= 138 && cr >= 125 && cr <= 188;
}

function medianOf(arr) {
  if (!arr.length) return 0;
  const s = [...arr].sort((a, b) => a - b);
  return s[Math.floor(s.length / 2)];
}

function landmarksToPolygon(landmarks, indices, fullWidth, fullHeight, offsetX = 0, offsetY = 0) {
  const pts = [];
  for (const idx of indices) {
    const lm = landmarks[idx];
    if (!lm) continue;
    pts.push({
      x: Math.max(0, Math.min(fullWidth - 1, lm.x * fullWidth)) - offsetX,
      y: Math.max(0, Math.min(fullHeight - 1, lm.y * fullHeight)) - offsetY
    });
  }
  return pts;
}

function shrinkPolygon(pts, factor = 0.86) {
  if (!pts || pts.length < 3 || factor >= 1) return pts;
  let cx = 0;
  let cy = 0;
  for (const p of pts) {
    cx += p.x;
    cy += p.y;
  }
  cx /= pts.length;
  cy /= pts.length;
  return pts.map((p) => ({
    x: cx + (p.x - cx) * factor,
    y: cy + (p.y - cy) * factor
  }));
}

function getRowFillSpans(poly, py, minX, maxX, crossingsBuf) {
  crossingsBuf.length = 0;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const yi = poly[i].y;
    const yj = poly[j].y;
    if ((yi > py) !== (yj > py)) {
      const x = ((poly[j].x - poly[i].x) * (py - yi)) / (yj - yi) + poly[i].x;
      crossingsBuf.push(x);
    }
  }
  crossingsBuf.sort((a, b) => a - b);
  return crossingsBuf;
}

export function samplePolygonRgb(imageData, polygon) {
  if (!polygon || polygon.length < 3) return null;

  const { width, height, data } = imageData;
  let minX = width - 1;
  let maxX = 0;
  let minY = height - 1;
  let maxY = 0;

  for (const p of polygon) {
    if (p.x < minX) minX = Math.floor(p.x);
    if (p.x > maxX) maxX = Math.ceil(p.x);
    if (p.y < minY) minY = Math.floor(p.y);
    if (p.y > maxY) maxY = Math.ceil(p.y);
  }

  minX = Math.max(0, minX);
  maxX = Math.min(width - 1, maxX);
  minY = Math.max(0, minY);
  maxY = Math.min(height - 1, maxY);

  const boxW = maxX - minX + 1;
  const boxH = maxY - minY + 1;
  if (boxW < 4 || boxH < 4) return null;

  // 3x2 spatial sub-patch grid for regional outlier rejection (hair/glare/frames)
  const GRID_COLS = 3;
  const GRID_ROWS = 2;
  const numPatches = GRID_COLS * GRID_ROWS;

  const makeBuckets = () =>
    Array.from({ length: numPatches }, () => ({
      count: 0,
      r: 0,
      g: 0,
      b: 0,
      rLin: 0,
      gLin: 0,
      bLin: 0,
      luma: 0,
      rgDiff: 0
    }));

  const skinPatches = makeBuckets();
  const nonGlarePatches = makeBuckets();

  let totalInPoly = 0;
  let glareRejected = 0;
  let skinAccepted = 0;
  let nonGlareAccepted = 0;

  const crossingsBuf = [];
  for (let y = minY; y <= maxY; y += 1) {
    const spans = getRowFillSpans(polygon, y + 0.5, minX, maxX, crossingsBuf);
    if (spans.length < 2) continue;
    const rowOffset = y * width;
    const gy = Math.min(GRID_ROWS - 1, Math.floor(((y - minY) * GRID_ROWS) / boxH));

    for (let s = 0; s + 1 < spans.length; s += 2) {
      const xStart = Math.max(minX, Math.ceil(spans[s] - 0.5));
      const xEnd = Math.min(maxX, Math.ceil(spans[s + 1] - 0.5) - 1);
      for (let x = xStart; x <= xEnd; x += 1) {
        totalInPoly += 1;

        const idx = (rowOffset + x) * 4;
        const r = data[idx];
        const g = data[idx + 1];
        const b = data[idx + 2];

        const luma = 0.299 * r + 0.587 * g + 0.114 * b;
        const chromaSpan = Math.max(r, g, b) - Math.min(r, g, b);

        if (luma < 14 || luma > 246 || (luma > 234 && chromaSpan < 14)) {
          glareRejected += 1;
          continue;
        }

        const gx = Math.min(GRID_COLS - 1, Math.floor(((x - minX) * GRID_COLS) / boxW));
        const pIdx = gy * GRID_COLS + gx;

        const rL = SRGB_TO_LINEAR_LUT[r];
        const gL = SRGB_TO_LINEAR_LUT[g];
        const bL = SRGB_TO_LINEAR_LUT[b];

        const ng = nonGlarePatches[pIdx];
        ng.count += 1;
        ng.r += r;
        ng.g += g;
        ng.b += b;
        ng.rLin += rL;
        ng.gLin += gL;
        ng.bLin += bL;
        ng.luma += luma;
        ng.rgDiff += r - g;
        nonGlareAccepted += 1;

        if (isYCbCrSkin(r, g, b)) {
          const sp = skinPatches[pIdx];
          sp.count += 1;
          sp.r += r;
          sp.g += g;
          sp.b += b;
          sp.rLin += rL;
          sp.gLin += gL;
          sp.bLin += bL;
          sp.luma += luma;
          sp.rgDiff += r - g;
          skinAccepted += 1;
        }
      }
    }
  }

  if (nonGlareAccepted < 20) return null;

  // Smoothly blend YCbCr skin-masked patches and non-glare patches near the 0.12-0.28 transition
  // to avoid discontinuous frame-to-frame binary step jumps when skinRatio fluctuates.
  const skinRatio = nonGlareAccepted > 0 ? skinAccepted / nonGlareAccepted : 0;
  const skinBlend = skinAccepted >= 20 ? Math.max(0, Math.min(1, (skinRatio - 0.12) / 0.16)) : 0;

  const validPatches = [];
  for (let pIdx = 0; pIdx < numPatches; pIdx += 1) {
    const sp = skinPatches[pIdx];
    const ng = nonGlarePatches[pIdx];
    if (ng.count < 4 && sp.count < 4) continue;

    const wSp = sp.count >= 4 ? skinBlend : 0;
    const wNg = 1 - wSp;
    const spCount = Math.max(1, sp.count);
    const ngCount = Math.max(1, ng.count);

    const effCount = wSp > 0 && wNg > 0 ? wSp * sp.count + wNg * ng.count : wSp > 0 ? sp.count : ng.count;
    const rMean = (wSp > 0 ? wSp * (sp.r / spCount) : 0) + (wNg > 0 ? wNg * (ng.r / ngCount) : 0);
    const gMean = (wSp > 0 ? wSp * (sp.g / spCount) : 0) + (wNg > 0 ? wNg * (ng.g / ngCount) : 0);
    const bMean = (wSp > 0 ? wSp * (sp.b / spCount) : 0) + (wNg > 0 ? wNg * (ng.b / ngCount) : 0);
    const rLinMean = (wSp > 0 ? wSp * (sp.rLin / spCount) : 0) + (wNg > 0 ? wNg * (ng.rLin / ngCount) : 0);
    const gLinMean = (wSp > 0 ? wSp * (sp.gLin / spCount) : 0) + (wNg > 0 ? wNg * (ng.gLin / ngCount) : 0);
    const bLinMean = (wSp > 0 ? wSp * (sp.bLin / spCount) : 0) + (wNg > 0 ? wNg * (ng.bLin / ngCount) : 0);
    const lumaMean = (wSp > 0 ? wSp * (sp.luma / spCount) : 0) + (wNg > 0 ? wNg * (ng.luma / ngCount) : 0);
    const rgMean = (wSp > 0 ? wSp * (sp.rgDiff / spCount) : 0) + (wNg > 0 ? wNg * (ng.rgDiff / ngCount) : 0);

    validPatches.push({
      count: effCount,
      r: rMean,
      g: gMean,
      b: bMean,
      rLin: rLinMean,
      gLin: gLinMean,
      bLin: bLinMean,
      luma: lumaMean,
      rgDiff: rgMean,
      robustWeight: 1
    });
  }

  // Smooth continuous Tukey/Cauchy outlier weighting instead of binary drop thresholds
  // so hair/shadow border patches never toggle on/off mid-window and create DC step spikes.
  let activePatchCount = validPatches.length;
  if (validPatches.length >= 3) {
    const lumas = validPatches.map((p) => p.luma);
    const rgDiffs = validPatches.map((p) => p.rgDiff);
    const medLuma = medianOf(lumas);
    const medRg = medianOf(rgDiffs);
    const madLuma = medianOf(lumas.map((v) => Math.abs(v - medLuma)));
    const madRg = medianOf(rgDiffs.map((v) => Math.abs(v - medRg)));
    const lumaThresh = Math.max(30, 2.8 * 1.4826 * madLuma);
    const rgThresh = Math.max(22, 2.8 * 1.4826 * madRg);

    let active = 0;
    for (const p of validPatches) {
      const nl = Math.abs(p.luma - medLuma) / lumaThresh;
      const nr = Math.abs(p.rgDiff - medRg) / rgThresh;
      const d2 = nl * nl + nr * nr;
      p.robustWeight = 1 / (1 + d2 * d2);
      if (p.robustWeight >= 0.25) active += 1;
    }
    activePatchCount = Math.max(1, active);
  }

  let totalWeight = 0;
  let totalPixels = 0;
  let rSum = 0;
  let gSum = 0;
  let bSum = 0;
  let rLinSum = 0;
  let gLinSum = 0;
  let bLinSum = 0;
  let lumaSum = 0;

  for (const p of validPatches) {
    const w = p.count * p.robustWeight;
    totalWeight += w;
    totalPixels += p.count * (p.robustWeight >= 0.25 ? 1 : p.robustWeight);
    rSum += p.r * w;
    gSum += p.g * w;
    bSum += p.b * w;
    rLinSum += p.rLin * w;
    gLinSum += p.gLin * w;
    bLinSum += p.bLin * w;
    lumaSum += p.luma * w;
  }

  if (totalPixels < 20 || totalWeight <= 1e-6) return null;

  return {
    r: rSum / totalWeight,
    g: gSum / totalWeight,
    b: bSum / totalWeight,
    rLin: rLinSum / totalWeight,
    gLin: gLinSum / totalWeight,
    bLin: bLinSum / totalWeight,
    pixelCount: Math.round(totalPixels),
    glareRatio: totalInPoly > 0 ? glareRejected / totalInPoly : 0,
    skinRatio,
    subPatchCount: activePatchCount,
    meanLuma: lumaSum / totalWeight
  };
}

/**
 * Computes a tight pixel bounding box around the active ROI landmarks so callers
 * can read back only the face region instead of the entire video frame.
 */
export function computeFaceRoiBounds(landmarks, fullWidth, fullHeight, padPx = 12) {
  const allIndices = [...FOREHEAD_INDICES, ...LEFT_CHEEK_INDICES, ...RIGHT_CHEEK_INDICES];
  let minX = fullWidth - 1;
  let maxX = 0;
  let minY = fullHeight - 1;
  let maxY = 0;
  let found = false;

  for (const idx of allIndices) {
    const lm = landmarks[idx];
    if (!lm) continue;
    found = true;
    const x = lm.x * fullWidth;
    const y = lm.y * fullHeight;
    if (x < minX) minX = x;
    if (x > maxX) maxX = x;
    if (y < minY) minY = y;
    if (y > maxY) maxY = y;
  }

  if (!found) {
    return { x: 0, y: 0, width: fullWidth, height: fullHeight };
  }

  const x0 = Math.max(0, Math.floor(minX) - padPx);
  const y0 = Math.max(0, Math.floor(minY) - padPx);
  const x1 = Math.min(fullWidth - 1, Math.ceil(maxX) + padPx);
  const y1 = Math.min(fullHeight - 1, Math.ceil(maxY) + padPx);
  return {
    x: x0,
    y: y0,
    width: Math.max(8, x1 - x0 + 1),
    height: Math.max(8, y1 - y0 + 1)
  };
}

export function extractRoisFromLandmarks(landmarks, imageData, prevCentroid = null, bboxOffset = null) {
  const fullWidth = bboxOffset?.fullWidth ?? imageData.width;
  const fullHeight = bboxOffset?.fullHeight ?? imageData.height;
  const offsetX = bboxOffset?.x ?? 0;
  const offsetY = bboxOffset?.y ?? 0;

  const foreheadLocal = shrinkPolygon(
    landmarksToPolygon(landmarks, FOREHEAD_INDICES, fullWidth, fullHeight, offsetX, offsetY),
    0.85
  );
  const leftCheekLocal = shrinkPolygon(
    landmarksToPolygon(landmarks, LEFT_CHEEK_INDICES, fullWidth, fullHeight, offsetX, offsetY),
    0.88
  );
  const rightCheekLocal = shrinkPolygon(
    landmarksToPolygon(landmarks, RIGHT_CHEEK_INDICES, fullWidth, fullHeight, offsetX, offsetY),
    0.88
  );

  const forehead = shrinkPolygon(
    landmarksToPolygon(landmarks, FOREHEAD_INDICES, fullWidth, fullHeight, 0, 0),
    0.85
  );
  const leftCheek = shrinkPolygon(
    landmarksToPolygon(landmarks, LEFT_CHEEK_INDICES, fullWidth, fullHeight, 0, 0),
    0.88
  );
  const rightCheek = shrinkPolygon(
    landmarksToPolygon(landmarks, RIGHT_CHEEK_INDICES, fullWidth, fullHeight, 0, 0),
    0.88
  );

  const eyeR = landmarks[RIGHT_EYE_OUTER];
  const eyeL = landmarks[LEFT_EYE_OUTER];
  const interOcularPx =
    eyeR && eyeL
      ? Math.max(16, Math.hypot((eyeL.x - eyeR.x) * fullWidth, (eyeL.y - eyeR.y) * fullHeight))
      : fullWidth * 0.22;

  const noseAnchor = landmarks[1] ?? landmarks[151];
  const centroid = noseAnchor
    ? { x: noseAnchor.x * fullWidth, y: noseAnchor.y * fullHeight }
    : { x: fullWidth / 2, y: fullHeight / 2 };

  const motionScore = prevCentroid
    ? Math.hypot(centroid.x - prevCentroid.x, centroid.y - prevCentroid.y) / interOcularPx
    : 0;

  return {
    polygons: { forehead, leftCheek, rightCheek },
    samples: {
      forehead: samplePolygonRgb(imageData, foreheadLocal),
      leftCheek: samplePolygonRgb(imageData, leftCheekLocal),
      rightCheek: samplePolygonRgb(imageData, rightCheekLocal)
    },
    motionScore,
    centroid,
    interOcularPx
  };
}
