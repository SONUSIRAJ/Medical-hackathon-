"""
Image Quality Assessment — SUB ROSA Prescription Scanner.

Scores an uploaded prescription image on three axes:
  • blur_score      — Laplacian variance (sharpness)
  • brightness_score— mean luminance acceptability
  • resolution_score— minimum dimension gate

Returns a dict with individual scores, final_score (0-100), passed (bool),
and human-readable guidance for the UI.

SAFETY: Runs entirely locally.  Original file is NEVER sent to any cloud API.
"""

from __future__ import annotations

import copy
import hashlib
import logging
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# --- Thresholds ------------------------------------------------------------- #
BLOCK_THRESHOLD    = 40    # < 40  → reject with retake message
WARN_THRESHOLD     = 65    # 40-64 → enhanced preprocessing path
MIN_DIMENSION      = 300   # px each axis
IDEAL_MIN_DIM      = 800   # px each axis for good quality
LAPLACIAN_SCALE    = 5.0   # Laplacian var divisor → 0-100 blur score

# --- Simple SHA-256 cache (keeps last 100 results for 1 h) ------------------ #
_CACHE_MAX  = 100
_CACHE_TTL  = 3600
_cache: dict[str, tuple[float, dict]] = {}


def _sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _cached(key: str) -> dict | None:
    entry = _cache.get(key)
    if entry and (time.time() - entry[0]) < _CACHE_TTL:
        return copy.deepcopy(entry[1])
    _cache.pop(key, None)
    return None


def _store(key: str, result: dict) -> None:
    if len(_cache) >= _CACHE_MAX:
        oldest = min(_cache, key=lambda k: _cache[k][0])
        _cache.pop(oldest, None)
    _cache[key] = (time.time(), copy.deepcopy(result))


def assess_quality(image_path: str) -> dict[str, Any]:
    """
    Assess prescription image quality.

    Returns
    -------
    dict with keys:
        blur_score, brightness_score, resolution_score,
        final_score (0-100), passed (bool),
        guidance (str), path (str)
    """
    cache_key = _sha256(image_path)
    cached = _cached(cache_key)
    if cached:
        logger.debug("quality_cache_hit path=%s", image_path)
        return cached

    result = _run_assessment(image_path)
    _store(cache_key, result)
    logger.info("quality_assessment path=%s score=%.1f passed=%s",
                image_path, result["final_score"], result["passed"])
    return result


def _run_assessment(image_path: str) -> dict[str, Any]:
    # ── Try OpenCV ────────────────────────────────────────────────────────── #
    try:
        import cv2
        import numpy as np

        img = cv2.imread(image_path)
        if img is None:
            return {
                "blur_score":       None,
                "brightness_score": None,
                "resolution_score": None,
                "final_score":      None,
                "resolution":       "unknown",
                "passed":           False,
                "quality_verified": False,
                "status":           "unreadable_image",
                "guidance":         "Cannot read image file.",
                "path":             image_path,
            }

        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # Blur (Laplacian variance)
        lap_var       = cv2.Laplacian(gray, cv2.CV_64F).var()
        blur_score    = float(min(100.0, lap_var / LAPLACIAN_SCALE))

        # Brightness (white-paper prescriptions typically sit in 120–252)
        mean_bright = float(np.mean(gray))
        if 120.0 <= mean_bright <= 252.0:
            brightness_score = 100.0
        elif mean_bright < 120.0:
            brightness_score = max(0.0, 100.0 - (120.0 - mean_bright) * 1.4)
        else:
            brightness_score = max(0.0, 100.0 - (mean_bright - 252.0) * 25.0)

        # Contrast (luminance standard deviation; low std = flat/washed-out text)
        std_contrast   = float(np.std(gray))
        contrast_score = float(min(100.0, std_contrast / 0.45))

        # Resolution
        min_dim = min(h, w)
        if min_dim < MIN_DIMENSION:
            resolution_score = 0.0
        elif min_dim >= IDEAL_MIN_DIM:
            resolution_score = 100.0
        else:
            resolution_score = (min_dim - MIN_DIMENSION) / (IDEAL_MIN_DIM - MIN_DIMENSION) * 100.0

        final_score = (
            blur_score       * 0.45 +
            brightness_score * 0.20 +
            contrast_score   * 0.15 +
            resolution_score * 0.20
        )
        passed = (
            final_score >= BLOCK_THRESHOLD
            and min_dim >= MIN_DIMENSION
            and brightness_score >= 30.0
            and blur_score >= 20.0
            and contrast_score >= 20.0
        )
        guidance = _guidance(
            final_score, blur_score, brightness_score,
            resolution_score, min_dim, mean_bright, contrast_score,
        )

        return {
            "blur_score":        round(blur_score,        1),
            "brightness_score":  round(brightness_score,  1),
            "contrast_score":    round(contrast_score,    1),
            "resolution_score":  round(resolution_score,  1),
            "final_score":       round(final_score,        1),
            "resolution":        f"{w}x{h}",
            "passed":            passed,
            "quality_verified":  True,
            "status":            "passed" if passed else "rejected_quality",
            "guidance":          guidance,
            "path":              image_path,
        }

    except ImportError:
        logger.warning("opencv_unavailable — quality check unavailable")
        return _bypass(image_path, "OpenCV not available; image quality could not be verified.")


def _bypass(image_path: str, reason: str) -> dict[str, Any]:
    return {
        "blur_score":       None,
        "brightness_score": None,
        "resolution_score": None,
        "final_score":      None,
        "resolution":       "unknown",
        "passed":           False,
        "quality_verified": False,
        "status":           "quality_check_unavailable",
        "guidance":         reason,
        "path":             image_path,
        "bypassed":         True,
    }


def _guidance(
    final: float,
    blur: float,
    bright: float,
    res: float,
    min_dim: int,
    mean_bright: float = 180.0,
    contrast: float = 80.0,
) -> str:
    if min_dim < MIN_DIMENSION:
        return "Image resolution is too low (< 300 px). Please retake at higher quality."
    tips = []
    if blur < 40:
        tips.append("image is blurry — hold the camera steady and ensure good lighting")
    if bright < 60 and mean_bright < 120.0:
        tips.append("image is too dark — move to a brighter area or turn on flash")
    elif bright < 60 and mean_bright > 252.0:
        tips.append("image is overexposed — reduce direct light on the prescription")
    if contrast < 20:
        tips.append("image contrast is too low — ensure dark ink on light paper")
    if res < 50:
        tips.append("resolution is low — move closer to the prescription")
    if not tips:
        if final >= WARN_THRESHOLD:
            return "Good image quality."
        return "Image quality is acceptable but enhancement will be applied."
    return "Quality issues detected: " + "; ".join(tips) + ". Please retake if possible."
