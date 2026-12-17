"""
Per-Item Confidence Scorer — SUB ROSA Prescription Scanner.

Deterministic (no randomness, no model inference).  Weights:

  ocr_confidence          0.30  — PaddleOCR (or HTR if HTR > OCR)
  drug_db_match           0.30  — exact 0.30, fuzzy≥0.85 0.20, fuzzy≥0.65 0.10, none 0.00
  ocr_llm_agreement       0.20  — RapidFuzz similarity between OCR text and LLM name
  valid_rx_format         0.20  — strength + frequency + formulation parse OK

Thresholds
----------
>= 0.85  → 'high'              (auto-verification path)
0.60-0.84→ 'medium'            (UI highlights uncertain tokens)
< 0.60   → 'low'               (mandatory clinician verification required)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

# Regex patterns for basic prescription field validation
_STRENGTH_RE  = re.compile(r"\d+(?:\.\d+)?\s*(?:mg|mcg|ml|g|iu|units?|%)", re.I)
_FREQ_TOKENS  = {
    "od","bd","tds","tid","qid","qds","sos","prn","stat","hs","ac","pc",
    "once","twice","thrice","daily","weekly","monthly",
    "once daily","twice daily","three times daily","four times daily",
    "as needed","immediately","at bedtime",
    "1-0-0","1-1-0","1-0-1","0-0-1","1-1-1",
}
_FORM_TOKENS  = {
    "tablet","tablets","tab","capsule","capsules","cap","syrup","syp",
    "injection","inj","inhaler","drops","cream","gel","ointment","suspension",
    "solution","patch","suppository","lozenge",
}


@dataclass
class ConfidenceResult:
    overall:    float       # 0.0 – 1.0
    level:      str         # 'high' | 'medium' | 'low'
    breakdown:  dict        # individual component scores
    safety_flags: list[str] # e.g. ['LOW_CONF_NAME', 'UNUSUAL_STRENGTH', 'MISSING_FREQ']


def score_item(
    ocr_confidence:   float,          # from OCRLine.confidence (or HTR if higher)
    drug_match_score: float,          # from DrugCandidate.score (0.0 if none)
    drug_match_type:  str,            # 'exact' | 'fuzzy' | 'none'
    ocr_text:         str,            # raw OCR/HTR text of the medicine line
    llm_name:         str,            # name as extracted by the LLM
    strength:         str,            # e.g. '500 mg'
    frequency:        str,            # e.g. 'BD' or '1-0-1'
    formulation:      str,            # e.g. 'Tablet'
    extra_flags:      Optional[list] = None,
) -> ConfidenceResult:
    flags: list[str] = list(extra_flags or [])

    # Component 1 — OCR confidence
    ocr_score = float(min(1.0, max(0.0, ocr_confidence)))
    ocr_component = ocr_score * 0.30

    # Component 2 — Drug DB match
    if drug_match_type == "exact":
        db_component = 0.30
    elif drug_match_type == "fuzzy" and drug_match_score >= 0.85:
        db_component = 0.20
    elif drug_match_type == "fuzzy" and drug_match_score >= 0.65:
        db_component = 0.10
    else:
        db_component = 0.00
        flags.append("UNVERIFIED_NAME")

    # Component 3 — OCR/LLM cross-agreement
    agreement = _fuzzy_ratio(ocr_text, llm_name)
    if agreement >= 0.90:
        cross_component = 0.20
    elif agreement >= 0.70:
        cross_component = 0.15
    elif agreement >= 0.50:
        cross_component = 0.08
    else:
        cross_component = 0.00
        flags.append("LOW_OCR_LLM_AGREEMENT")

    # Component 4 — Valid Rx format
    format_score = 0.0
    if strength and _STRENGTH_RE.search(strength):
        format_score += 0.07
    else:
        flags.append("MISSING_OR_INVALID_STRENGTH")

    if frequency and frequency.lower().strip() in _FREQ_TOKENS:
        format_score += 0.07
    else:
        flags.append("MISSING_OR_UNUSUAL_FREQ")

    if formulation and formulation.lower().strip() in _FORM_TOKENS:
        format_score += 0.06

    format_component = min(format_score, 0.20)

    overall = round(
        ocr_component + db_component + cross_component + format_component,
        3
    )
    overall = min(1.0, overall)

    if overall >= 0.85:
        level = "high"
    elif overall >= 0.60:
        level = "medium"
        flags.append("HIGHLIGHT_UNCERTAIN_TOKENS") if "HIGHLIGHT_UNCERTAIN_TOKENS" not in flags else None
    else:
        level = "low"
        flags.append("REQUIRES_CLINICIAN_VERIFICATION")

    return ConfidenceResult(
        overall=overall,
        level=level,
        breakdown={
            "ocr_confidence":    round(ocr_component,    3),
            "drug_db_match":     round(db_component,     3),
            "ocr_llm_agreement": round(cross_component,  3),
            "rx_format":         round(format_component, 3),
        },
        safety_flags=flags,
    )


def _fuzzy_ratio(a: str, b: str) -> float:
    """WRatio similarity normalised to [0,1]."""
    if not a or not b:
        return 0.0
    try:
        from rapidfuzz import fuzz
        return fuzz.WRatio(a.lower(), b.lower()) / 100.0
    except ImportError:
        # Fallback: Jaro-Winkler style comparison (no deps)
        a, b = a.lower(), b.lower()
        common = sum(1 for c in a if c in b)
        if not common:
            return 0.0
        return (common / len(a) + common / len(b)) / 2.0
