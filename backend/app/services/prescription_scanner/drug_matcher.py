"""
Drug Fuzzy Matcher — SUB ROSA Prescription Scanner.

Matches OCR/LLM-extracted drug names against the local `medicine_catalog` table.

Design
------
• Uses RapidFuzz WRatio (handles abbreviations, transpositions) + optional
  Double Metaphone phonetic fallback.
• Returns top-3 candidates ranked by similarity score.
• SAFETY: Never auto-corrects when best score < AUTO_VERIFY_THRESHOLD.
  Caller is expected to present candidates and require human selection.
• Normalises common prefixes (Tab., Cap., Syp., Inj., Cream, etc.) and
  trailing strength tokens before matching.

Thresholds
----------
AUTO_VERIFY_THRESHOLD = 0.92  → exact/near-exact match (auto-link allowed)
SUGGEST_THRESHOLD     = 0.65  → show as candidate but require human pick
Below 0.65            → flag as UNVERIFIED_NAME, block auto-population
"""

from __future__ import annotations

import logging
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

AUTO_VERIFY_THRESHOLD = 0.92
SUGGEST_THRESHOLD     = 0.65

# Regex to strip leading formulation prefixes
_PREFIX_RE = re.compile(
    r"^(?:tab\.?|tablet\.?|cap\.?|capsule\.?|syp\.?|syr\.?|syrup\.?|"
    r"inj\.?|injection\.?|drops?\.?|oint\.?|ointment\.?|cream\.?|gel\.?|"
    r"susp\.?|suspension\.?|sol\.?|solution\.?|t\.)\s+",
    re.IGNORECASE,
)
# Strip trailing strength tokens like '500 mg', '10mg/5ml'
_STRENGTH_RE = re.compile(
    r"\s+\d+(?:\.\d+)?\s*(?:mg|mcg|ml|g|iu|units?|%)[^\s]*.*$",
    re.IGNORECASE,
)


@dataclass
class DrugCandidate:
    catalog_id:   str
    generic_name: str
    brand_names:  list[str]
    score:        float          # 0.0 – 1.0
    match_type:   str            # 'exact', 'fuzzy', 'phonetic', 'none'


@dataclass
class MatchResult:
    input_name:                    str
    normalized_name:               str
    top_candidates:                list[DrugCandidate]   # up to 3, ranked by score
    best_match:                    Optional[DrugCandidate]
    catalog_match_status:          str                   # 'exact_catalog_match' | 'fuzzy_catalog_candidate' | 'unverified_name'
    clinical_verification_status:  str                   # Always 'pending_clinician_verification' — never auto-approved
    safety_flag:                   str                   # '' | 'UNVERIFIED_NAME' | 'LOW_CONF_MATCH'


def normalize_drug_name(name: str) -> str:
    """Strip prefixes, strength tokens, brackets."""
    n = _PREFIX_RE.sub("", name.strip())
    n = re.sub(r"\s*\(.*?\)", "", n)
    n = _STRENGTH_RE.sub("", n)
    return n.strip()


def _load_catalog(db_path: Path) -> list[dict]:
    """Load all entries from medicine_catalog."""
    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, generic_name, brand_names_json FROM medicine_catalog"
        ).fetchall()
        conn.close()
        import json
        return [
            {
                "id":         r["id"],
                "generic_name": r["generic_name"],
                "brand_names":  json.loads(r["brand_names_json"] or "[]"),
            }
            for r in rows
        ]
    except Exception as exc:
        logger.warning("catalog_load_error error=%s", exc)
        return []


def match_drug(
    name: str,
    db_path: Path,
    top_k: int = 3,
) -> MatchResult:
    """
    Match a raw drug name against medicine_catalog.

    Parameters
    ----------
    name     : str  — raw name from OCR/LLM
    db_path  : Path — path to subrosa.db
    top_k    : int  — number of candidates to return

    Returns
    -------
    MatchResult
    """
    try:
        from rapidfuzz import fuzz, process as rfprocess
    except ImportError:
        logger.warning("rapidfuzz_unavailable — drug matching disabled")
        return MatchResult(
            input_name=name,
            normalized_name=normalize_drug_name(name),
            top_candidates=[],
            best_match=None,
            catalog_match_status="unverified_name",
            clinical_verification_status="pending_clinician_verification",
            safety_flag="UNVERIFIED_NAME",
        )

    catalog = _load_catalog(db_path)
    if not catalog:
        return MatchResult(
            input_name=name,
            normalized_name=normalize_drug_name(name),
            top_candidates=[],
            best_match=None,
            catalog_match_status="unverified_name",
            clinical_verification_status="pending_clinician_verification",
            safety_flag="UNVERIFIED_NAME",
        )

    norm_input = normalize_drug_name(name).lower()

    # Build a flat list of (search_key, entry) for all generic + brand names
    choices: list[tuple[str, dict]] = []
    for entry in catalog:
        choices.append((entry["generic_name"].lower(), entry))
        for brand in entry["brand_names"]:
            choices.append((brand.lower(), entry))

    keys   = [c[0] for c in choices]
    scored = rfprocess.extract(norm_input, keys, scorer=fuzz.WRatio, limit=top_k * 3)

    # Deduplicate by catalog_id keeping best score
    seen:  dict[str, float] = {}
    ranked: list[tuple[float, dict]] = []
    for matched_key, score, idx in scored:
        entry   = choices[idx][1]
        cat_id  = entry["id"]
        norm_sc = score / 100.0
        if cat_id not in seen or seen[cat_id] < norm_sc:
            seen[cat_id] = norm_sc
            ranked.append((norm_sc, entry))

    # Sort and take top_k unique
    ranked.sort(key=lambda x: x[0], reverse=True)
    deduped: list[DrugCandidate] = []
    seen_ids: set[str] = set()
    for norm_sc, entry in ranked:
        if entry["id"] in seen_ids:
            continue
        seen_ids.add(entry["id"])
        if norm_sc >= AUTO_VERIFY_THRESHOLD:
            mtype = "exact"
        elif norm_sc >= SUGGEST_THRESHOLD:
            mtype = "fuzzy"
        else:
            mtype = "none"
        deduped.append(DrugCandidate(
            catalog_id=entry["id"],
            generic_name=entry["generic_name"],
            brand_names=entry["brand_names"],
            score=round(norm_sc, 3),
            match_type=mtype,
        ))
        if len(deduped) >= top_k:
            break

    best = deduped[0] if deduped else None
    if not best or best.score < SUGGEST_THRESHOLD:
        catalog_status = "unverified_name"
        flag = "UNVERIFIED_NAME"
    elif best.score < AUTO_VERIFY_THRESHOLD:
        catalog_status = "fuzzy_catalog_candidate"
        flag = "LOW_CONF_MATCH"
    else:
        catalog_status = "exact_catalog_match"
        flag = ""

    return MatchResult(
        input_name=name,
        normalized_name=normalize_drug_name(name),
        top_candidates=deduped,
        best_match=best,
        catalog_match_status=catalog_status,
        clinical_verification_status="pending_clinician_verification",
        safety_flag=flag,
    )
