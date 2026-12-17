"""
Lab Extractor — ADITYA Laboratory Intelligence Module.

Deterministically extracts structured laboratory parameters from OCR text lines.

Supported panels:
  CBC        — Hemoglobin, RBC, WBC, Platelets, Hematocrit, MCV, MCH, MCHC
  Glucose    — Fasting Glucose, Random Glucose, Post-prandial Glucose
  HbA1c      — Glycated Haemoglobin
  LFT        — ALT, AST, ALP, Bilirubin (total/direct), Albumin, Total Protein
  KFT/RFT    — Creatinine, Urea/BUN, eGFR, Uric Acid
  Thyroid    — TSH, T3, T4, Free T3, Free T4
  Lipid      — Total Cholesterol, HDL, LDL, Triglycerides, VLDL
  Vitamins   — Vitamin B12, Vitamin D (25-OH)
  Iron       — Serum Iron, TIBC, Ferritin, Transferrin Saturation
  Electrolytes — Sodium, Potassium, Chloride, Bicarbonate, Calcium, Magnesium

Design principles:
  - Only extract when both a recognized test name AND a numeric value are present.
  - Never invent reference ranges not present in the OCR text.
  - Preserve original text, comparators (<, >), units and source line index.
  - Distinguish comparator-qualified values from exact values explicitly.
  - Avoid mis-parsing dates, IDs, ratios and table artefacts as results.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# PARAMETER REGISTRY
# Maps canonical test name → list of regex patterns that match OCR variants.
# Patterns are case-insensitive and anchored at word boundaries.
# ─────────────────────────────────────────────────────────────────────────────

_PARAM_ALIASES: dict[str, list[str]] = {
    # CBC
    "Hemoglobin":          [r"h[ae]moglobin", r"\bh\.?b\.?\b", r"\bhgb\b"],
    "RBC Count":           [r"\brbc\s*count\b", r"\brbc\b", r"red\s+blood\s+cell\s+count"],
    "WBC Count":           [r"\bwbc\s*count\b", r"\bwbc\b", r"white\s+blood\s+cell\s+count",
                            r"total\s+leucocyte\s+count", r"\btlc\b"],
    "Platelet Count":      [r"\bplatelet\s*count\b", r"\bplatelets?\b", r"\bplt\b",
                            r"thrombocyte\s*count"],
    "Hematocrit":          [r"\bhematocrit\b", r"\bhaematocrit\b", r"\bpacked\s+cell\s+volume\b",
                            r"\bpcv\b", r"\bhct\b"],
    "MCV":                 [r"\bmcv\b", r"mean\s+corpuscular\s+volume"],
    "MCH":                 [r"\bmch\b", r"mean\s+corpuscular\s+h[ae]moglobin\b"],
    "MCHC":                [r"\bmchc\b", r"mean\s+corpuscular\s+h[ae]moglobin\s+conc"],
    "Neutrophils":         [r"\bneutrophils?\b", r"\bneut\.?\b", r"\bpolymorphs?\b"],
    "Lymphocytes":         [r"\blymphocytes?\b", r"\blymph\.?\b"],
    "Monocytes":           [r"\bmonocytes?\b", r"\bmono\.?\b"],
    "Eosinophils":         [r"\beosinophils?\b", r"\beos\.?\b"],
    "Basophils":           [r"\bbasophils?\b", r"\bbaso\.?\b"],
    # Glucose / Diabetes
    "Fasting Glucose":     [r"fasting\s+(?:blood\s+)?(?:glucose|sugar)", r"fbg\b", r"fbs\b",
                            r"fasting\s+plasma\s+glucose"],
    "Random Glucose":      [r"random\s+(?:blood\s+)?(?:glucose|sugar)", r"rbs\b", r"rbg\b",
                            r"casual\s+(?:blood\s+)?glucose"],
    "Post-prandial Glucose": [r"post[\s\-]?prandial\s+(?:blood\s+)?(?:glucose|sugar)",
                              r"pp\s*bg\b", r"pp\s*bs\b", r"2\s*h(?:our|r)?\s+post\s+(?:glucose|meal)"],
    "HbA1c":               [r"\bhba1c\b", r"glycated\s+h[ae]moglobin", r"glycosylated\s+h[ae]moglobin",
                            r"a1c\b", r"hb\s*a1c\b"],
    # LFT
    "ALT":                 [r"\balt\b", r"alanine\s+(?:amino)?transferase", r"sgpt\b"],
    "AST":                 [r"\bast\b", r"aspartate\s+(?:amino)?transferase", r"sgot\b"],
    "ALP":                 [r"\balp\b", r"alkaline\s+phosphatase"],
    "Total Bilirubin":     [r"total\s+bilirubin", r"\bserum\s+bilirubin\b", r"\bt\.?\s*bili(?:rubin)?\b"],
    "Direct Bilirubin":    [r"direct\s+bilirubin", r"\bd\.?\s*bili(?:rubin)?\b"],
    "Indirect Bilirubin":  [r"indirect\s+bilirubin", r"\bi\.?\s*bili(?:rubin)?\b"],
    "Albumin":             [r"\bserum\s+albumin\b", r"\balbumin\b"],
    "Total Protein":       [r"total\s+protein"],
    "GGT":                 [r"\bggt\b", r"gamma[\s\-]glutamyl\s+transferase"],
    # KFT / RFT
    "Creatinine":          [r"\bserum\s+creatinine\b", r"\bcreatinine\b", r"\bcreat\.?\b"],
    "Blood Urea Nitrogen":  [r"\bbun\b", r"blood\s+urea\s+nitrogen", r"\burea\s+nitrogen\b"],
    "Urea":                [r"\bserum\s+urea\b", r"\burea\b"],
    "eGFR":                [r"\begfr\b", r"estimated\s+glomerular\s+filtration",
                            r"gfr\b"],
    "Uric Acid":           [r"\buric\s+acid\b", r"\bserum\s+urate\b"],
    # Thyroid
    "TSH":                 [r"\btsh\b", r"thyroid\s+stimulating\s+hormone",
                            r"thyrotropin"],
    "T3":                  [r"\btotal\s+t3\b", r"\bserum\s+t3\b", r"triiodothyronine\b"],
    "Free T3":             [r"\bfree\s+t3\b", r"\bft3\b", r"free\s+triiodothyronine"],
    "T4":                  [r"\btotal\s+t4\b", r"\bserum\s+t4\b", r"\bthyroxine\b"],
    "Free T4":             [r"\bfree\s+t4\b", r"\bft4\b", r"free\s+thyroxine"],
    # Lipid Profile
    "Total Cholesterol":   [r"total\s+cholesterol", r"\btc\b(?!\s*cells?)"],
    "HDL Cholesterol":     [r"hdl[\s\-]?(?:cholesterol|c)\b", r"high\s+density\s+lipoprotein"],
    "LDL Cholesterol":     [r"ldl[\s\-]?(?:cholesterol|c)\b", r"low\s+density\s+lipoprotein"],
    "Triglycerides":       [r"\btriglycerides?\b", r"\btg\b", r"\btriacylglycerol\b"],
    "VLDL Cholesterol":    [r"\bvldl[\s\-]?(?:cholesterol|c)?\b"],
    # Vitamins
    "Vitamin B12":         [r"vitamin\s+b[\s\-]?12", r"\bb12\b", r"cobalamin"],
    "Vitamin D":           [r"vitamin\s+d[\s\-]?(?:25[\s\-]?oh)?\b", r"25[\s\-]?oh[\s\-]?vitamin[\s\-]?d",
                            r"25[\s\-]?hydroxyvitamin\s+d", r"calcidiol"],
    # Iron Studies
    "Serum Iron":          [r"serum\s+iron", r"\biron\b(?!\s*deficiency)"],
    "TIBC":                [r"\btibc\b", r"total\s+iron\s+binding\s+capacity"],
    "Ferritin":            [r"\bferritin\b"],
    "Transferrin Saturation": [r"transferrin\s+saturation", r"\btsats?\b"],
    # Electrolytes
    "Sodium":              [r"\bserum\s+sodium\b", r"\bna\b(?!\+?\s*\d)"],
    "Potassium":           [r"\bserum\s+potassium\b", r"\bk\+?\b(?!\s*cells?)"],
    "Chloride":            [r"\bserum\s+chloride\b", r"\bcl\b(?!\s*\d)"],
    "Bicarbonate":         [r"\bbicarbonate\b", r"\bhco3?\b", r"\bco2\b(?!\s+test)"],
    "Calcium":             [r"\bserum\s+calcium\b", r"\bcalcium\b"],
    "Magnesium":           [r"\bserum\s+magnesium\b", r"\bmagnesium\b", r"\bmg\b(?!\s*/\s*dl)"],
    "Phosphorus":          [r"\bphosphorus\b", r"\bphosphate\b"],
}

# Compile aliases into (canonical_name, compiled_regex) pairs, longest names first
# to avoid partial matches (e.g. "Bilirubin" matching before "Total Bilirubin").
_COMPILED_PARAMS: list[tuple[str, re.Pattern]] = []
for _name in sorted(_PARAM_ALIASES, key=len, reverse=True):
    _patterns = _PARAM_ALIASES[_name]
    _combined = "|".join(f"(?:{p})" for p in _patterns)
    _COMPILED_PARAMS.append((_name, re.compile(_combined, re.IGNORECASE)))


# ─────────────────────────────────────────────────────────────────────────────
# VALUE EXTRACTION PATTERNS
# ─────────────────────────────────────────────────────────────────────────────

# Comparator + numeric value (e.g. "< 5.2", ">200", "11.4", "-3.5")
_VALUE_PATTERN = re.compile(
    r"""
    (?P<comparator>[<>]=?)?               # optional comparator
    \s*
    (?P<value>-?\d{1,6}(?:[.,]\d{1,4})?) # integer or decimal (comma or dot)
    """,
    re.VERBOSE,
)

# Reference range: "3.5 - 5.5"  or "(3.5-5.5)"  or "3.50–5.50"
_RANGE_PATTERN = re.compile(
    r"""
    \(?\s*
    (?P<low>-?\d{1,6}(?:[.,]\d{1,4})?)
    \s*[-–—]\s*
    (?P<high>-?\d{1,6}(?:[.,]\d{1,4})?)
    \s*\)?
    """,
    re.VERBOSE,
)

# Date patterns to exclude from value extraction (DD/MM/YYYY, YYYY-MM-DD, etc.)
_DATE_PATTERN = re.compile(
    r"""
    (?:\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}) |  # DD/MM/YYYY
    (?:\d{4}[/\-\.]\d{1,2}[/\-\.]\d{1,2})       # YYYY-MM-DD
    """,
    re.VERBOSE,
)

# Collection date line markers
_COLLECTION_DATE_PATTERNS = [
    re.compile(r"(?:collection|collected|sample|report|tested?|date)[:\s]+(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4})", re.IGNORECASE),
    re.compile(r"(\d{1,4}[/\-\.]\d{1,2}[/\-\.]\d{1,4})"),  # fallback bare date
]

# Lab name line markers
_LAB_NAME_PATTERNS = [
    re.compile(r"(?:laboratory|lab|diagnostic|pathology|centre|center|clinic|hospital)[:\s]+(.+)", re.IGNORECASE),
]

# Lines that are likely headers/footers/artefacts — skip entirely
_SKIP_LINE_PATTERN = re.compile(
    r"""
    ^\s*(
      page\s*\d+ |
      ^\d+\s*of\s*\d+ |
      www\. |
      http |
      report\s*generated |
      authorised\s*by |
      signature |
      lab\s*director |
      print\s*date
    )\s*$
    """,
    re.IGNORECASE | re.VERBOSE,
)


# ─────────────────────────────────────────────────────────────────────────────
# DATA STRUCTURES
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class ExtractedLabResult:
    """Raw extraction output from a single OCR line or block."""
    # Identification
    canonical_name: str              # normalized test name from registry
    original_text: str               # the full OCR line(s) as-is

    # Value
    original_value: str              # exact extracted value string
    comparator: Optional[str]        # '<', '>', '<=', '>=' or None
    numeric_value: Optional[float]   # parsed float; None if unparseable

    # Units and ranges (never guessed)
    original_unit: Optional[str]
    reference_low: Optional[float]
    reference_high: Optional[float]
    reference_text: Optional[str]    # raw range string from OCR

    # Provenance
    source_line_id: int              # OCR line index
    ocr_confidence: float            # per-line OCR confidence
    page_number: Optional[int]       # if multi-page image was split

    # Metadata
    collection_date: Optional[str] = None
    lab_name: Optional[str] = None

    # Flags
    low_confidence: bool = False     # True if ocr_confidence < threshold


# ─────────────────────────────────────────────────────────────────────────────
# UNIT EXTRACTION
# ─────────────────────────────────────────────────────────────────────────────

# Common units in lab reports
_UNIT_PATTERNS = [
    # Concentration
    r"g\s*/\s*d[Ll]", r"mg\s*/\s*d[Ll]", r"µg\s*/\s*d[Ll]", r"ug\s*/\s*d[Ll]",
    r"ng\s*/\s*m[Ll]", r"pg\s*/\s*m[Ll]", r"nmol\s*/\s*[Ll]", r"µmol\s*/\s*[Ll]",
    r"pmol\s*/\s*[Ll]", r"mmol\s*/\s*[Ll]", r"mEq\s*/\s*[Ll]", r"mIU\s*/\s*m[Ll]",
    r"IU\s*/\s*[Ll]", r"U\s*/\s*[Ll]", r"µIU\s*/\s*m[Ll]", r"uIU\s*/\s*m[Ll]",
    # Cell counts
    r"×?\s*10[³3]\s*/\s*[µu][Ll]", r"×?\s*10[⁶6]\s*/\s*[µu][Ll]",
    r"cells?\s*/\s*[µu][Ll]", r"cells?\s*/\s*cumm",
    r"×?\s*10[³3]\s*/\s*m[Mm]3?", r"×?\s*10[⁶6]\s*/\s*m[Mm]3?",
    # Percentage / ratio
    r"%", r"ratio",
    # Other
    r"fl\b", r"pg\b", r"g\s*/\s*L\b",
    r"m[Ll]\s*/\s*min\s*/\s*1\.73\s*m[²2]",
]
_UNIT_REGEX = re.compile(
    r"\b(" + "|".join(_UNIT_PATTERNS) + r")\b",
    re.IGNORECASE,
)

# OCR confidence below which we flag as low
_LOW_CONF_THRESHOLD = 0.65


# ─────────────────────────────────────────────────────────────────────────────
# EXTRACTOR CLASS
# ─────────────────────────────────────────────────────────────────────────────

class LabExtractor:
    """
    Extracts structured lab parameters from a list of OCRLine objects.

    Usage:
        extractor = LabExtractor()
        results = extractor.extract(ocr_result.lines)
    """

    def extract(
        self,
        lines: list,
        page_number: Optional[int] = None,
    ) -> list[ExtractedLabResult]:
        """
        Process each OCR line and return a list of ExtractedLabResult.

        Parameters
        ----------
        lines       : list[OCRLine]  — from run_ocr()
        page_number : int | None     — page index if multi-page

        Returns
        -------
        list[ExtractedLabResult]  (may be empty if no parameters found)
        """
        results: list[ExtractedLabResult] = []
        collection_date = self._find_collection_date(lines)
        lab_name = self._find_lab_name(lines)

        for line in lines:
            text = line.text.strip()
            if not text or _SKIP_LINE_PATTERN.match(text):
                continue
            if _DATE_PATTERN.fullmatch(text.strip()):
                continue  # standalone date row; skip

            matched = self._match_param(text)
            if matched is None:
                continue

            canonical_name, match_end = matched

            value_str, comparator, numeric_val = self._extract_value(text, after_pos=match_end)
            if value_str is None:
                continue  # no numeric value → not a result line

            unit = self._extract_unit(text, value_str)
            ref_low, ref_high, ref_text = self._extract_reference_range(text, value_str)

            result = ExtractedLabResult(
                canonical_name=canonical_name,
                original_text=text,
                original_value=value_str,
                comparator=comparator,
                numeric_value=numeric_val,
                original_unit=unit,
                reference_low=ref_low,
                reference_high=ref_high,
                reference_text=ref_text,
                source_line_id=line.line_id,
                ocr_confidence=line.confidence,
                page_number=page_number,
                collection_date=collection_date,
                lab_name=lab_name,
                low_confidence=(line.confidence < _LOW_CONF_THRESHOLD),
            )
            results.append(result)
            logger.debug(
                "extracted param=%s value=%s%s unit=%s line=%d conf=%.2f",
                canonical_name, comparator or "", value_str,
                unit, line.line_id, line.confidence,
            )

        return results

    # ── private helpers ──────────────────────────────────────────────────────

    def _match_param(self, text: str) -> Optional[tuple[str, int]]:
        """Return (canonical_name, match_end_index) if any alias matches the line, else None."""
        for name, pattern in _COMPILED_PARAMS:
            m = pattern.search(text)
            if m:
                return name, m.end()
        return None

    def _extract_value(self, text: str, after_pos: int = 0) -> tuple[Optional[str], Optional[str], Optional[float]]:
        """
        Extract the first plausible numeric value from the line after the test name.
        Returns (original_value_str, comparator_str_or_None, numeric_float_or_None).
        Excludes dates and pure ID numbers.
        """
        # Search only after the matched parameter name so digits like "1" in "HbA1c"
        # or "12" in "Vitamin B12" are never mistaken for result values.
        tail = text[after_pos:]
        # Remove dates from text before searching for values
        clean = _DATE_PATTERN.sub(" ", tail)

        m = _VALUE_PATTERN.search(clean)
        if m is None:
            return None, None, None

        raw_val = m.group("value").replace(",", ".")
        comparator = m.group("comparator") or None

        try:
            numeric = float(raw_val)
        except ValueError:
            numeric = None

        # Sanity: reject implausibly large values that are probably IDs (>99999)
        if numeric is not None and abs(numeric) > 99_999:
            return None, None, None

        return raw_val, comparator, numeric

    def _extract_unit(self, text: str, value_str: str) -> Optional[str]:
        """Find the first recognizable unit string after the value in the line."""
        # Look for unit after the value position
        value_pos = text.find(value_str)
        search_region = text[value_pos:] if value_pos >= 0 else text
        m = _UNIT_REGEX.search(search_region)
        if m:
            return m.group(0).strip()
        return None

    def _extract_reference_range(
        self, text: str, value_str: str
    ) -> tuple[Optional[float], Optional[float], Optional[str]]:
        """
        Parse a reference range that appears in the same line as the value.
        Only returns a range when unambiguously paired (parenthesised, or after a known separator).
        Never invents a range.
        """
        # Strategy: look for explicit parenthesised range OR a "ref:" / "normal:" marker
        # Avoid re-parsing the value itself as the range low or high

        # Parenthesised range: "(3.5-5.5)" or "[3.5-5.5]"
        paren_match = re.search(r"[\(\[]\s*(" + _RANGE_PATTERN.pattern + r")\s*[\)\]]", text, re.VERBOSE)
        if paren_match:
            inner = paren_match.group(0)
            rm = _RANGE_PATTERN.search(inner)
            if rm and rm.group("low") != value_str and rm.group("high") != value_str:
                try:
                    return (
                        float(rm.group("low").replace(",", ".")),
                        float(rm.group("high").replace(",", ".")),
                        inner.strip("()[] "),
                    )
                except ValueError:
                    pass

        # Labelled range: "Ref: 3.5-5.5" or "Normal: 3.5 - 5.5"
        labelled = re.search(
            r"(?:ref(?:erence)?|normal|range)[:\s]+(" + _RANGE_PATTERN.pattern + r")",
            text, re.IGNORECASE | re.VERBOSE,
        )
        if labelled:
            rm = _RANGE_PATTERN.search(labelled.group(0))
            if rm:
                try:
                    return (
                        float(rm.group("low").replace(",", ".")),
                        float(rm.group("high").replace(",", ".")),
                        labelled.group(0).strip(),
                    )
                except ValueError:
                    pass

        return None, None, None

    def _find_collection_date(self, lines: list) -> Optional[str]:
        """Scan all lines for a collection/sample date."""
        for line in lines:
            for pat in _COLLECTION_DATE_PATTERNS[:1]:  # Use labelled patterns only
                m = pat.search(line.text)
                if m:
                    return m.group(1).strip()
        return None

    def _find_lab_name(self, lines: list) -> Optional[str]:
        """Scan first 10 lines for a lab name."""
        for line in lines[:10]:
            for pat in _LAB_NAME_PATTERNS:
                m = pat.search(line.text)
                if m:
                    candidate = m.group(1).strip()
                    if 3 < len(candidate) < 80:
                        return candidate
        return None
