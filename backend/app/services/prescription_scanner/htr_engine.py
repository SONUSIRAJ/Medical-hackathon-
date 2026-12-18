"""
Selective Handwriting Recognition (HTR) Engine — SUB ROSA Prescription Scanner.

Runs TrOCR (microsoft/trocr-base-handwritten, MIT license) on individual
image crops whose PaddleOCR confidence is below LOW_CONF_THRESHOLD.

Key design decisions
--------------------
• Lazy import — the server starts even without torch/transformers installed.
• Only processes low-confidence crops → CPU usage bounded on macOS.
• Returns "" (empty) gracefully when model is unavailable.
• All processing is local — zero PHI sent to external services.
"""

from __future__ import annotations

import logging
import numpy as np
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.services.prescription_scanner.ocr_engine import OCRLine

logger = logging.getLogger(__name__)

MODEL_NAME = "microsoft/trocr-base-handwritten"

_processor = None
_model     = None
_device    = None
_load_attempted = False


def _load_model():
    global _processor, _model, _device, _load_attempted
    if _load_attempted:
        return
    _load_attempted = True
    try:
        import torch
        from transformers import TrOCRProcessor, VisionEncoderDecoderModel
        from PIL import Image  # noqa: F401 — verify PIL available

        _device    = torch.device("cpu")   # CPU-only on macOS dev
        _processor = TrOCRProcessor.from_pretrained(MODEL_NAME)
        _model     = VisionEncoderDecoderModel.from_pretrained(MODEL_NAME)
        _model     = _model.to(_device)
        _model.eval()
        logger.info("htr_model_loaded model=%s device=%s", MODEL_NAME, _device)
    except Exception as exc:
        logger.warning("htr_model_unavailable reason=%s — HTR will be skipped", exc)
        _processor = _model = _device = None


@property
def _available() -> bool:
    _load_model()
    return _model is not None


def recognize_crop(crop_bgr: np.ndarray) -> tuple[str, float]:
    """
    Run TrOCR on a single OpenCV BGR crop.

    Returns (text, confidence) where confidence is in [0, 1].
    Returns ("", 0.0) when the model is unavailable.
    """
    _load_model()
    if _model is None:
        return "", 0.0

    try:
        import torch
        import cv2
        from PIL import Image

        rgb   = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
        pil   = Image.fromarray(rgb)
        pixel = _processor(images=pil, return_tensors="pt").pixel_values.to(_device)

        with torch.no_grad():
            out = _model.generate(
                pixel,
                output_scores=True,
                return_dict_in_generate=True,
                max_new_tokens=48,
            )

        text = _processor.batch_decode(out.sequences, skip_special_tokens=True)[0].strip()

        # Approximate confidence: geometric mean of max-token probabilities
        probs = []
        for scores_t in out.scores:
            p = torch.softmax(scores_t, dim=-1).max().item()
            probs.append(p)
        conf = float(np.prod(probs) ** (1.0 / len(probs))) if probs else 0.0

        return text, conf

    except Exception as exc:
        logger.warning("htr_recognize_error error=%s", exc)
        return "", 0.0


def enhance_low_conf_lines(
    image_path: str,
    ocr_result,          # OCRResult
) -> dict[int, tuple[str, float]]:
    """
    For every low-confidence line in `ocr_result`, crop the original image
    and run TrOCR.

    Returns a dict mapping line_id → (htr_text, htr_confidence).
    """
    if not ocr_result.low_conf_indices:
        return {}

    _load_model()
    if _model is None:
        logger.info("htr_skipped — model not loaded")
        return {}

    try:
        import cv2
        img = cv2.imread(image_path)
        if img is None:
            return {}
    except ImportError:
        return {}

    results: dict[int, tuple[str, float]] = {}
    for idx in ocr_result.low_conf_indices:
        line = ocr_result.lines[idx]
        crop = _crop_bbox(img, line.bbox)
        if crop is None or crop.size == 0:
            continue
        text, conf = recognize_crop(crop)
        if text:
            results[idx] = (text, conf)
            logger.debug("htr_line line_id=%d paddle_conf=%.2f htr_conf=%.2f text=%r",
                         idx, line.confidence, conf, text)

    return results


def _crop_bbox(img, bbox: list, pad: int = 4):
    """Crop a 4-point polygon bounding box with padding."""
    if not bbox:
        return None
    xs = [p[0] for p in bbox]
    ys = [p[1] for p in bbox]
    h, w = img.shape[:2]
    x1 = max(0,  int(min(xs)) - pad)
    y1 = max(0,  int(min(ys)) - pad)
    x2 = min(w,  int(max(xs)) + pad)
    y2 = min(h,  int(max(ys)) + pad)
    crop = img[y1:y2, x1:x2]
    return crop if crop.size > 0 else None
