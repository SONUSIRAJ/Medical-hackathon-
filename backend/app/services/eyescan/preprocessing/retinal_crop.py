"""Retinal-region detection: black-border removal and bounding-box crop.

Heuristic, OpenCV-only: the fundus region is the largest bright connected
component against the (near-)black surround. If no sufficiently large component
is found the result is ``found=False`` — that is an explicit outcome, never a
guess.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2
import numpy as np


@dataclass
class RetinalRegion:
    found: bool
    bbox: Optional[Tuple[int, int, int, int]]  # (x, y, w, h) in full-image pixels
    mask: Optional[np.ndarray]  # uint8 full-image mask (0/255), filled region
    area_fraction: float  # filled region area / image area
    circularity: float  # 4*pi*A / P^2 (1.0 = perfect circle)
    center_offset: float  # distance of region centroid from image centre, normalised to [0,1]
    reasons: List[str]

    def to_metrics(self) -> dict:
        return {
            "retina_found": bool(self.found),
            "retina_area_fraction": float(self.area_fraction),
            "retina_circularity": float(self.circularity),
            "retina_center_offset": float(self.center_offset),
        }


def _not_found(reason: str) -> RetinalRegion:
    return RetinalRegion(
        found=False,
        bbox=None,
        mask=None,
        area_fraction=0.0,
        circularity=0.0,
        center_offset=1.0,
        reasons=[reason],
    )


def detect_retinal_region(rgb: np.ndarray, *, threshold: int = 12, min_area_fraction: float = 0.03) -> RetinalRegion:
    """Find the retinal region in an RGB uint8 image.

    Args:
        rgb: RGB uint8 array (H, W, 3).
        threshold: grayscale threshold separating retinal tissue from black border.
        min_area_fraction: components smaller than this are ignored.
    """
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        return _not_found("unexpected image shape (expected RGB)")
    height, width = rgb.shape[:2]
    image_area = float(width * height)
    if image_area <= 0:
        return _not_found("empty image")

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    _, binary = cv2.threshold(gray, int(threshold), 255, cv2.THRESH_BINARY)

    # Remove thin noise and merge nearby tissue; keep the operation small so
    # small-pupil images are not erased.
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=2)
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel, iterations=1)

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if num_labels <= 1:
        return _not_found("no retinal region detected (image appears blank or too dark)")

    areas = stats[1:, cv2.CC_STAT_AREA]
    largest_index = int(np.argmax(areas)) + 1
    if float(areas[largest_index - 1]) / image_area < min_area_fraction:
        return _not_found("no retinal region detected (largest bright region is too small)")

    component = (labels == largest_index).astype(np.uint8) * 255
    contours, _ = cv2.findContours(component, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return _not_found("retinal region contour could not be extracted")

    contour = max(contours, key=cv2.contourArea)
    filled = np.zeros((height, width), dtype=np.uint8)
    cv2.drawContours(filled, [contour], -1, 255, thickness=cv2.FILLED)

    filled_area = float(cv2.countNonZero(filled))
    area_fraction = filled_area / image_area
    if area_fraction < min_area_fraction:
        return _not_found("no retinal region detected (filled region is too small)")

    x, y, w, h = cv2.boundingRect(contour)
    perimeter = float(cv2.arcLength(contour, True))
    circularity = float((4.0 * np.pi * filled_area) / (perimeter * perimeter)) if perimeter > 0 else 0.0
    circularity = max(0.0, min(1.0, circularity))

    moments = cv2.moments(filled, binaryImage=True)
    if moments["m00"] > 0:
        cx = moments["m10"] / moments["m00"]
        cy = moments["m01"] / moments["m00"]
    else:
        cx, cy = x + w / 2.0, y + h / 2.0
    half_diag = 0.5 * float(np.hypot(width, height))
    center_offset = float(np.hypot(cx - width / 2.0, cy - height / 2.0) / half_diag) if half_diag > 0 else 1.0
    center_offset = max(0.0, min(1.0, center_offset))

    reasons: List[str] = []
    return RetinalRegion(
        found=True,
        bbox=(int(x), int(y), int(w), int(h)),
        mask=filled,
        area_fraction=area_fraction,
        circularity=circularity,
        center_offset=center_offset,
        reasons=reasons,
    )
