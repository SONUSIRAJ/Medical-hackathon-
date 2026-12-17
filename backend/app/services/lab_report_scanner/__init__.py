"""
Lab Report Scanner — ADITYA Laboratory Intelligence Module.

Reuses existing OCR infrastructure (prescription_scanner/ocr_engine.py,
preprocess.py) to extract structured laboratory parameters from uploaded
medical report images.

Modules:
  lab_extractor  — deterministic regex extraction of lab parameters
  lab_validator  — numeric/unit/range validation; confidence scoring
  lab_pipeline   — orchestration: upload → preprocess → OCR → extract → store

SAFETY CONSTRAINTS:
  - Original extracted text is always preserved alongside normalized values.
  - Missing values, units or reference ranges remain None; never guessed.
  - Abnormal results are retained and flagged for review, not rejected.
  - Uncertain OCR lines are flagged; a human review is required.
  - No clinical decisions are made; only structure and provenance are recorded.
"""

from .lab_extractor import LabExtractor, ExtractedLabResult
from .lab_validator import LabValidator, ValidatedLabResult
from .lab_pipeline import run_lab_pipeline

__all__ = [
    "LabExtractor",
    "ExtractedLabResult",
    "LabValidator",
    "ValidatedLabResult",
    "run_lab_pipeline",
]
