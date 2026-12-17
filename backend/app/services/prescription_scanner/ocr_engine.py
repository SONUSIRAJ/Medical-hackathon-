"""
OCR Engine — SUB ROSA Prescription Scanner.

Uses PaddleOCR (PP-OCRv5, Apache-2.0) for local text detection and recognition.

Each extracted line exposes:
  • text          — recognized text
  • confidence    — per-line OCR confidence (0.0-1.0)
  • bbox          — 4-point polygon [[x,y], ...]
  • engine        — 'paddle'

PaddleOCR is imported lazily so the server starts even if paddleocr is not installed;
a clear warning is logged in that case and an empty result is returned gracefully.

SAFETY: Entirely local — no data is sent to any cloud API.
"""

from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

LOW_CONF_THRESHOLD = 0.65   # lines below this will be re-tried by htr_engine

_OCR_CACHE: dict[str, tuple[float, "OCRResult"]] = {}
_CACHE_TTL  = 3600
_CACHE_MAX  = 100

_paddle_instance = None


def _get_paddle():
    global _paddle_instance
    if _paddle_instance is None:
        try:
            from paddleocr import PaddleOCR
            _paddle_instance = PaddleOCR(use_textline_orientation=True, lang="en")
            logger.info("paddleocr_loaded")
        except Exception as exc:
            logger.warning("paddleocr_unavailable reason=%s", exc)
            _paddle_instance = None
    return _paddle_instance


@dataclass
class OCRLine:
    text: str
    confidence: float
    bbox: list = field(default_factory=list)   # [[x,y], [x,y], [x,y], [x,y]]
    engine: str = "paddle"
    line_id: int = 0


@dataclass
class OCRResult:
    lines: list[OCRLine] = field(default_factory=list)
    full_text: str = ""
    avg_confidence: float = 0.0
    low_conf_indices: list[int] = field(default_factory=list)


def _sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _cached(key: str) -> OCRResult | None:
    entry = _OCR_CACHE.get(key)
    if entry and (time.time() - entry[0]) < _CACHE_TTL:
        return entry[1]
    _OCR_CACHE.pop(key, None)
    return None


def _store(key: str, result: OCRResult) -> None:
    if len(_OCR_CACHE) >= _CACHE_MAX:
        oldest = min(_OCR_CACHE, key=lambda k: _OCR_CACHE[k][0])
        _OCR_CACHE.pop(oldest, None)
    _OCR_CACHE[key] = (time.time(), result)


def run_ocr(image_path: str) -> OCRResult:
    """
    Run PaddleOCR on the given image file.
    Returns an OCRResult with per-line bboxes and confidence scores.
    Low-confidence line indices are listed in result.low_conf_indices.
    """
    cache_key = _sha256(image_path)
    cached = _cached(cache_key)
    if cached:
        logger.debug("ocr_cache_hit path=%s", image_path)
        return cached

    result = _run_paddle(image_path)
    _store(cache_key, result)
    logger.info("ocr_done path=%s lines=%d avg_conf=%.2f low_conf=%d",
                image_path, len(result.lines), result.avg_confidence,
                len(result.low_conf_indices))
    return result


def _run_paddle(image_path: str) -> OCRResult:
    ocr = _get_paddle()
    if ocr is None:
        logger.warning("paddleocr_not_available — returning empty OCRResult")
        return OCRResult()

    try:
        raw = ocr.predict(image_path)
    except Exception as exc:
        logger.error("paddleocr_error path=%s error=%s", image_path, exc)
        return OCRResult()

    if not raw or not raw[0]:
        return OCRResult()

    # PaddleOCR 3.x structure: list of dicts/OCRResult objects
    record = raw[0]
    dt_polys   = record.get("dt_polys", []) or []
    rec_texts  = record.get("rec_texts", record.get("rec_text", [])) or []
    rec_scores = record.get("rec_scores", record.get("rec_score", [])) or []

    lines: list[OCRLine] = []
    low_conf: list[int]  = []

    for idx, (poly, text, score) in enumerate(zip(dt_polys, rec_texts, rec_scores)):
        # Normalise polygon to list[list[int]] (poly may be a numpy.ndarray)
        bbox = [[int(p[0]), int(p[1])] for p in poly] if (poly is not None and len(poly) > 0) else []
        line = OCRLine(
            text=text.strip(),
            confidence=float(score),
            bbox=bbox,
            engine="paddle",
            line_id=idx,
        )
        lines.append(line)
        if float(score) < LOW_CONF_THRESHOLD:
            low_conf.append(idx)

    full_text = "\n".join(l.text for l in lines)
    avg_conf  = (sum(l.confidence for l in lines) / len(lines)) if lines else 0.0

    return OCRResult(
        lines=lines,
        full_text=full_text,
        avg_confidence=avg_conf,
        low_conf_indices=low_conf,
    )
