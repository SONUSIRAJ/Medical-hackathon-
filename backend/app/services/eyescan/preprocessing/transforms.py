"""Geometric transforms and normalisation helpers for EyeScan preprocessing."""

from __future__ import annotations

from typing import Tuple

import cv2
import numpy as np

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def resize_image(image: np.ndarray, size: int) -> np.ndarray:
    """Resize the image to (size, size) using area interpolation when shrinking."""
    target = (int(size), int(size))
    shrinking = image.shape[0] > size or image.shape[1] > size
    interpolation = cv2.INTER_AREA if shrinking else cv2.INTER_LINEAR
    return cv2.resize(image, target, interpolation=interpolation)


def pad_to_square(image: np.ndarray, *, fill: int = 0) -> Tuple[np.ndarray, Tuple[int, int]]:
    """Pad an image to a square canvas with black fill. Returns (square, (x_offset, y_offset))."""
    height, width = image.shape[:2]
    side = max(height, width)
    canvas = np.full((side, side) + image.shape[2:], fill, dtype=image.dtype)
    x_offset = (side - width) // 2
    y_offset = (side - height) // 2
    canvas[y_offset:y_offset + height, x_offset:x_offset + width] = image
    return canvas, (x_offset, y_offset)


def crop_square(image: np.ndarray, bbox: Tuple[int, int, int, int], output_size: int) -> np.ndarray:
    """Crop the bbox, pad to a square with black and resize to output_size."""
    x, y, w, h = (int(v) for v in bbox)
    height, width = image.shape[:2]
    x0 = max(0, min(x, width - 1))
    y0 = max(0, min(y, height - 1))
    x1 = max(x0 + 1, min(x + w, width))
    y1 = max(y0 + 1, min(y + h, height))
    crop = image[y0:y1, x0:x1]
    square, _ = pad_to_square(crop)
    return resize_image(square, output_size)


def resize_with_pad(image: np.ndarray, output_size: int) -> np.ndarray:
    """Pad the full image to square and resize (used when no retinal region is found)."""
    square, _ = pad_to_square(image)
    return resize_image(square, output_size)


def to_float01(image: np.ndarray) -> np.ndarray:
    """Convert uint8 RGB to float32 in [0, 1]."""
    return image.astype(np.float32) / 255.0


def normalize_imagenet(image: np.ndarray) -> np.ndarray:
    """Convert uint8 RGB to ImageNet-normalised float32 (H, W, 3)."""
    array = to_float01(image)
    return (array - IMAGENET_MEAN) / IMAGENET_STD
