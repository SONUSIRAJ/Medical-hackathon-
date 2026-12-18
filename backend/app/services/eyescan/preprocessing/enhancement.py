"""Optional enhancement steps for EyeScan preprocessing.

Both steps are off by default (``PreprocessingConfig.apply_clahe`` /
``apply_illumination_norm``) because enhancement is not assumed to improve
model accuracy — it is a configuration option to be compared in experiments.
"""

from __future__ import annotations

import cv2
import numpy as np


def apply_clahe(rgb: np.ndarray, *, clip_limit: float = 2.0, tile_grid: int = 8) -> np.ndarray:
    """Contrast-limited adaptive histogram equalisation on the LAB L channel."""
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=float(clip_limit), tileGridSize=(int(tile_grid), int(tile_grid)))
    l_equalised = clahe.apply(l_channel)
    merged = cv2.merge([l_equalised, a_channel, b_channel])
    return cv2.cvtColor(merged, cv2.COLOR_LAB2RGB)


def normalize_illumination(rgb: np.ndarray, *, sigma: float = 25.0) -> np.ndarray:
    """Flatten uneven illumination by subtracting a heavily blurred background."""
    if sigma <= 0:
        return rgb.copy()
    background = cv2.GaussianBlur(rgb, (0, 0), float(sigma))
    flattened = rgb.astype(np.float32) - background.astype(np.float32) + 128.0
    return np.clip(flattened, 0, 255).astype(np.uint8)
