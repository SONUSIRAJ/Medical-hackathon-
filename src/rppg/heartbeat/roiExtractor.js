/**
 * Multi-ROI Facial Polygon Extraction (Forehead, Left Cheek, Right Cheek)
 * with specular glare and dark shadow rejection.
 */

export const FOREHEAD_INDICES = [10, 338, 297, 299, 337, 151, 108, 69, 67, 109];
export const RIGHT_CHEEK_INDICES = [117, 118, 101, 36, 205, 187, 123];
export const LEFT_CHEEK_INDICES = [346, 347, 330, 266, 425, 411, 352];

const RIGHT_EYE_OUTER = 33;
const LEFT_EYE_OUTER = 263;

function landmarksToPolygon(landmarks, indices, width, height) {
  const pts = [];
  for (const idx of indices) {
    const lm = landmarks[idx];
    if (!lm) continue;
    pts.push({
      x: Math.max(0, Math.min(width - 1, lm.x * width)),
      y: Math.max(0, Math.min(height - 1, lm.y * height))
    });
  }
  return pts;
}

function pointInPolygon(px, py, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i].x;
    const yi = poly[i].y;
    const xj = poly[j].x;
    const yj = poly[j].y;

    const intersect =
      yi > py !== yj > py && px < ((xj - xi) * (py - yi)) / (yj - yi + 1e-12) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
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

  const areaEstimate = boxW * boxH;
  const stride = areaEstimate > 8000 ? 2 : 1;

  let totalInPoly = 0;
  let accepted = 0;
  let glareRejected = 0;
  let rSum = 0;
  let gSum = 0;
  let bSum = 0;
  let lumaSum = 0;

  for (let y = minY; y <= maxY; y += stride) {
    const rowOffset = y * width;
    for (let x = minX; x <= maxX; x += stride) {
      if (!pointInPolygon(x + 0.5, y + 0.5, polygon)) continue;
      totalInPoly += 1;

      const idx = (rowOffset + x) * 4;
      const r = data[idx];
      const g = data[idx + 1];
      const b = data[idx + 2];

      const luma = 0.299 * r + 0.587 * g + 0.114 * b;
      const maxCh = Math.max(r, g, b);
      const minCh = Math.min(r, g, b);
      const chromaSpan = maxCh - minCh;

      if (luma < 16 || luma > 246 || (luma > 234 && chromaSpan < 14)) {
        glareRejected += 1;
        continue;
      }

      rSum += r;
      gSum += g;
      bSum += b;
      lumaSum += luma;
      accepted += 1;
    }
  }

  if (accepted < 20) return null;

  return {
    r: rSum / accepted,
    g: gSum / accepted,
    b: bSum / accepted,
    pixelCount: accepted,
    glareRatio: totalInPoly > 0 ? glareRejected / totalInPoly : 0,
    meanLuma: lumaSum / accepted
  };
}

export function extractRoisFromLandmarks(landmarks, imageData, prevCentroid = null) {
  const { width, height } = imageData;

  const forehead = landmarksToPolygon(landmarks, FOREHEAD_INDICES, width, height);
  const leftCheek = landmarksToPolygon(landmarks, LEFT_CHEEK_INDICES, width, height);
  const rightCheek = landmarksToPolygon(landmarks, RIGHT_CHEEK_INDICES, width, height);

  const eyeR = landmarks[RIGHT_EYE_OUTER];
  const eyeL = landmarks[LEFT_EYE_OUTER];
  const interOcularPx =
    eyeR && eyeL
      ? Math.max(16, Math.hypot((eyeL.x - eyeR.x) * width, (eyeL.y - eyeR.y) * height))
      : width * 0.22;

  const noseAnchor = landmarks[1] ?? landmarks[151];
  const centroid = noseAnchor
    ? { x: noseAnchor.x * width, y: noseAnchor.y * height }
    : { x: width / 2, y: height / 2 };

  const motionScore = prevCentroid
    ? Math.hypot(centroid.x - prevCentroid.x, centroid.y - prevCentroid.y) / interOcularPx
    : 0;

  return {
    polygons: { forehead, leftCheek, rightCheek },
    samples: {
      forehead: samplePolygonRgb(imageData, forehead),
      leftCheek: samplePolygonRgb(imageData, leftCheek),
      rightCheek: samplePolygonRgb(imageData, rightCheek)
    },
    motionScore,
    centroid,
    interOcularPx
  };
}
