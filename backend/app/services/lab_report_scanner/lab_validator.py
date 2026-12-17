"""
Lab Validator — ADITYA Laboratory Intelligence Module.

Validates extracted lab results for:
  - Numeric plausibility (value within physiological bounds per parameter)
  - Unit recognition (flag unknown units, never substitute)
  - Reference range comparison (clinical abnormality flagging)
  - OCR confidence (reliability flagging)
  - Required fields (original_value must exist; units and ranges may be absent)

SAFETY RULES:
  - Abnormal results are VALID results. They are retained and flagged for
    clinician review; they must NOT be rejected.
  - Only reject when: value cannot be parsed as a number, or the extraction
    is fundamentally ambiguous (e.g. value == reference range boundary only).
  - Never invent reference ranges. Only compare when both low and high are
    present in the extracted data.
  - Keep OCR reliability (low_confidence flag) separate from clinical
    abnormality (abnormality_status).
  - review_needed = True when: low OCR confidence OR missing required fields
    OR value outside reference range.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Optional

from .lab_extractor import ExtractedLabResult

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# PHYSIOLOGICAL PLAUSIBILITY BOUNDS
# These are very wide safety rails, not normal reference ranges.
# They catch gross extraction errors (e.g. a date digit being read as a value).
# Source: extremes ever reported in literature (not clinical normals).
# ─────────────────────────────────────────────────────────────────────────────

_PLAUSIBILITY_BOUNDS: dict[str, tuple[float, float]] = {
    "Hemoglobin":          (1.0, 25.0),
    "RBC Count":           (0.5, 10.0),
    "WBC Count":           (0.1, 500.0),
    "Platelet Count":      (1.0, 3000.0),
    "Hematocrit":          (3.0, 75.0),
    "MCV":                 (40.0, 150.0),
    "MCH":                 (10.0, 50.0),
    "MCHC":                (20.0, 45.0),
    "Neutrophils":         (0.0, 100.0),
    "Lymphocytes":         (0.0, 100.0),
    "Monocytes":           (0.0, 30.0),
    "Eosinophils":         (0.0, 50.0),
    "Basophils":           (0.0, 10.0),
    "Fasting Glucose":     (10.0, 2000.0),   # mg/dL range
    "Random Glucose":      (10.0, 3000.0),
    "Post-prandial Glucose": (10.0, 3000.0),
    "HbA1c":               (1.0, 25.0),
    "ALT":                 (1.0, 10000.0),
    "AST":                 (1.0, 10000.0),
    "ALP":                 (1.0, 10000.0),
    "Total Bilirubin":     (0.01, 100.0),
    "Direct Bilirubin":    (0.0, 50.0),
    "Indirect Bilirubin":  (0.0, 50.0),
    "Albumin":             (0.5, 10.0),
    "Total Protein":       (1.0, 15.0),
    "GGT":                 (1.0, 5000.0),
    "Creatinine":          (0.1, 30.0),
    "Blood Urea Nitrogen": (1.0, 500.0),
    "Urea":                (1.0, 500.0),
    "eGFR":                (1.0, 300.0),
    "Uric Acid":           (0.5, 30.0),
    "TSH":                 (0.001, 1000.0),
    "T3":                  (0.1, 20.0),
    "Free T3":             (0.5, 50.0),
    "T4":                  (0.5, 30.0),
    "Free T4":             (0.1, 10.0),
    "Total Cholesterol":   (20.0, 1500.0),
    "HDL Cholesterol":     (1.0, 200.0),
    "LDL Cholesterol":     (1.0, 1000.0),
    "Triglycerides":       (5.0, 10000.0),
    "VLDL Cholesterol":    (1.0, 500.0),
    "Vitamin B12":         (0.1, 10000.0),
    "Vitamin D":           (0.1, 500.0),
    "Serum Iron":          (1.0, 1000.0),
    "TIBC":                (50.0, 1000.0),
    "Ferritin":            (0.1, 50000.0),
    "Transferrin Saturation": (0.1, 100.0),
    "Sodium":              (60.0, 200.0),
    "Potassium":           (1.0, 15.0),
    "Chloride":            (50.0, 180.0),
    "Bicarbonate":         (1.0, 60.0),
    "Calcium":             (1.0, 20.0),
    "Magnesium":           (0.1, 10.0),
    "Phosphorus":          (0.1, 20.0),
}

# Known valid unit tokens (not exhaustive — just for flagging unknowns)
_KNOWN_UNITS = {
    "g/dl", "g/l", "mg/dl", "mg/l", "µg/dl", "ug/dl", "ng/ml", "pg/ml",
    "nmol/l", "µmol/l", "pmol/l", "mmol/l", "meq/l", "miu/ml", "iu/l",
    "u/l", "µiu/ml", "uiu/ml", "fl", "pg", "%", "ratio",
    "ml/min/1.73m²", "ml/min/1.73m2", "cells/µl", "cells/cumm",
    "×10³/µl", "×10⁶/µl", "10³/µl", "10⁶/µl",
}


# ─────────────────────────────────────────────────────────────────────────────
# DATA STRUCTURE
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class ValidatedLabResult:
    """
    Final validated lab result, ready for database storage.

    Preserves ALL original extracted information.
    Adds validation metadata but never modifies original values.
    """
    # Identity
    canonical_name: str
    original_text: str

    # Values — preserved as-is from extraction
    original_value: str
    comparator: Optional[str]
    numeric_value: Optional[float]
    original_unit: Optional[str]
    reference_low: Optional[float]
    reference_high: Optional[float]
    reference_text: Optional[str]

    # Provenance
    source_line_id: int
    ocr_confidence: float
    page_number: Optional[int]
    collection_date: Optional[str]
    lab_name: Optional[str]

    # Validation outputs
    validation_status: str           # "valid" | "invalid" | "uncertain"
    validation_notes: list[str]      # human-readable validation messages

    # Clinical flags (independent of OCR reliability)
    abnormality_status: str          # "normal" | "low" | "high" | "unknown"
    is_abnormal: bool                # True if outside reference range (when range available)

    # Review flags
    low_confidence: bool             # True if OCR confidence below threshold
    review_needed: bool              # True if human verification required
    review_reasons: list[str]        # why review is needed


# ─────────────────────────────────────────────────────────────────────────────
# VALIDATOR CLASS
# ─────────────────────────────────────────────────────────────────────────────

class LabValidator:
    """
    Validates a list of ExtractedLabResult objects.

    Accepts: results from LabExtractor.extract()
    Returns: list of ValidatedLabResult

    Rejects only results with no parseable numeric value.
    Flags abnormal, low-confidence and uncertain results for review.
    """

    def validate(self, extracted: list[ExtractedLabResult]) -> list[ValidatedLabResult]:
        validated = []
        for item in extracted:
            result = self._validate_one(item)
            if result is not None:
                validated.append(result)
        return validated

    def _validate_one(self, item: ExtractedLabResult) -> Optional[ValidatedLabResult]:
        notes: list[str] = []
        review_reasons: list[str] = []

        # ── 1. Numeric parsability ───────────────────────────────────────── #
        if item.numeric_value is None:
            # Cannot parse numeric value → invalid extraction
            logger.debug("reject param=%s reason=no_numeric original=%r",
                         item.canonical_name, item.original_value)
            return None

        if not math.isfinite(item.numeric_value):
            return None

        numeric = item.numeric_value
        validation_status = "valid"

        # ── 2. Plausibility bounds ───────────────────────────────────────── #
        bounds = _PLAUSIBILITY_BOUNDS.get(item.canonical_name)
        if bounds:
            lo, hi = bounds
            if not (lo <= numeric <= hi):
                # Could be a unit mismatch (e.g. mmol vs mg) rather than error
                # Flag as uncertain rather than invalid; still retain the result
                validation_status = "uncertain"
                notes.append(
                    f"Value {numeric} is outside physiological plausibility range "
                    f"[{lo}, {hi}] for {item.canonical_name}. "
                    f"Possible unit mismatch or OCR error."
                )
                review_reasons.append("implausible_value")

        # ── 3. Unit recognition ──────────────────────────────────────────── #
        if item.original_unit is None:
            notes.append("Unit not found in source text.")
            review_reasons.append("missing_unit")
        else:
            unit_lower = item.original_unit.lower().strip()
            if unit_lower not in _KNOWN_UNITS:
                notes.append(f"Unit '{item.original_unit}' not in recognized list; preserved as-is.")

        # ── 4. Reference range ───────────────────────────────────────────── #
        is_abnormal = False
        abnormality_status = "unknown"

        if item.reference_low is not None and item.reference_high is not None:
            if item.comparator in ("<", "<="):
                # Comparator-qualified: cannot determine abnormality definitively
                abnormality_status = "uncertain"
                notes.append(f"Value is comparator-qualified ({item.comparator}{numeric}); "
                              f"abnormality check skipped.")
                review_reasons.append("comparator_value")
            else:
                if numeric < item.reference_low:
                    is_abnormal = True
                    abnormality_status = "low"
                    review_reasons.append("below_reference_range")
                elif numeric > item.reference_high:
                    is_abnormal = True
                    abnormality_status = "high"
                    review_reasons.append("above_reference_range")
                else:
                    abnormality_status = "normal"
        else:
            if item.reference_low is None and item.reference_high is None:
                notes.append("No reference range found in source text.")

        # ── 5. OCR confidence ────────────────────────────────────────────── #
        if item.low_confidence:
            review_reasons.append("low_ocr_confidence")
            notes.append(
                f"OCR confidence {item.ocr_confidence:.2f} is below threshold. "
                f"Manual review of source text recommended."
            )

        # ── 6. Comparator note ───────────────────────────────────────────── #
        if item.comparator and item.comparator not in ("<", "<="):
            # e.g. ">" or ">=" — flag for review
            review_reasons.append("comparator_value")
            notes.append(f"Value is comparator-qualified ({item.comparator}).")

        review_needed = len(review_reasons) > 0

        return ValidatedLabResult(
            canonical_name=item.canonical_name,
            original_text=item.original_text,
            original_value=item.original_value,
            comparator=item.comparator,
            numeric_value=numeric,
            original_unit=item.original_unit,
            reference_low=item.reference_low,
            reference_high=item.reference_high,
            reference_text=item.reference_text,
            source_line_id=item.source_line_id,
            ocr_confidence=item.ocr_confidence,
            page_number=item.page_number,
            collection_date=item.collection_date,
            lab_name=item.lab_name,
            validation_status=validation_status,
            validation_notes=notes,
            abnormality_status=abnormality_status,
            is_abnormal=is_abnormal,
            low_confidence=item.low_confidence,
            review_needed=review_needed,
            review_reasons=review_reasons,
        )
