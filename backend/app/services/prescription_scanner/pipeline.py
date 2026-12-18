"""
Prescription Scanner Pipeline — SUB ROSA ADITYA Module.

Orchestrates the full 12-step scan:
  1. Quality gate
  2. Preprocessing (keep original)
  3. PaddleOCR text detection + recognition
  4. Selective HTR on low-confidence lines
  5. AI-powered structured extraction
  6. Drug dictionary matching (top-3 candidates)
  7. Strength / formulation / frequency validation
  8. Per-item confidence scoring
  9. Persist to prescription_scans + prescription_scan_items
 10. Return structured result dict

Caller is responsible for:
  - Human correction & approval (Phase C API endpoints)
  - Scoped RAG medicine explanations (after verification)
  - History & reminders sync (triggered on clinician approval)
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

ROOT_DIR    = Path(__file__).resolve().parents[4]
RUNTIME_DIR = ROOT_DIR / "backend" / "runtime_data"
UPLOAD_DIR  = RUNTIME_DIR / "uploads"
DB_PATH     = RUNTIME_DIR / "subrosa.db"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def run_scan_pipeline(
    image_path:     str,
    patient_id:     str,
    document_id:    Optional[str],
    actor_user_id:  str,
) -> dict[str, Any]:
    """
    Run the full prescription scan pipeline.

    Returns a dict with:
        scan_id, patient_id, quality, ocr_lines, extracted, items,
        overall_confidence, verification_status, errors
    """
    scan_id = uuid.uuid4().hex
    errors: list[str] = []

    # ── 1. Quality Gate ──────────────────────────────────────────────────── #
    from app.services.prescription_scanner.quality import (
        assess_quality, BLOCK_THRESHOLD, WARN_THRESHOLD,
    )
    quality = assess_quality(image_path)
    if not quality.get("passed", False):
        return {
            "scan_id":           scan_id,
            "patient_id":        patient_id,
            "quality":           quality,
            "quality_verified":  quality.get("quality_verified", False),
            "status":            quality.get("status", "rejected_quality"),
            "guidance":          quality["guidance"],
            "items":             [],
            "overall_confidence": 0.0,
            "errors":            [quality["guidance"]],
        }

    # ── 2. Preprocessing ─────────────────────────────────────────────────── #
    prep_dir = str(UPLOAD_DIR / patient_id / "preprocessed")
    from app.services.prescription_scanner.preprocess import preprocess_image
    prep = preprocess_image(image_path, prep_dir)
    ocr_target = prep["preprocessed_path"]

    # ── 3. OCR ──────────────────────────────────────────────────────────── #
    from app.services.prescription_scanner.ocr_engine import run_ocr
    ocr_result = run_ocr(ocr_target)

    # ── 4. Selective HTR on low-confidence lines ─────────────────────────── #
    from app.services.prescription_scanner.htr_engine import enhance_low_conf_lines
    htr_enhancements = enhance_low_conf_lines(ocr_target, ocr_result)

    # Merge HTR into OCR result (take HTR if HTR conf > OCR conf)
    for idx, (htr_text, htr_conf) in htr_enhancements.items():
        line = ocr_result.lines[idx]
        if htr_conf > line.confidence and htr_text:
            line.text        = htr_text
            line.confidence  = htr_conf
            line.engine      = "trocr"

    # Rebuild full_text after HTR merge
    ocr_result.full_text = "\n".join(l.text for l in ocr_result.lines)

    # ── 5. AI Extraction ─────────────────────────────────────────────────── #
    from app.services.prescription_scanner.extractor import ExtractedPrescription, extract_prescription
    if len(ocr_result.full_text.strip()) < 5:
        extracted = ExtractedPrescription(
            extraction_ok=False,
            error_message="Insufficient OCR text detected for structured extraction.",
        )
        extraction_status = "skipped_empty_ocr"
        errors.append(extracted.error_message)
    else:
        extracted = await extract_prescription(ocr_result.full_text, ocr_result.lines)
        if not extracted.extraction_ok:
            extraction_status = "failed_timeout" if "timed out" in extracted.error_message.lower() else "failed_ai_error"
            errors.append(f"Extraction error: {extracted.error_message}")
        else:
            extraction_status = "completed"

    # ── 6-8. Match, verify, score ────────────────────────────────────────── #
    from app.services.prescription_scanner.drug_matcher import match_drug
    from app.services.prescription_scanner.confidence import score_item

    items: list[dict] = []
    scan_confs: list[float] = []

    for sort_idx, med in enumerate(extracted.medicines):
        item_id = uuid.uuid4().hex

        # Pick the OCR line conf for this medicine (average of source lines)
        line_confs = [
            ocr_result.lines[i].confidence
            for i in med.source_line_ids
            if 0 <= i < len(ocr_result.lines)
        ]
        ocr_conf = sum(line_confs) / len(line_confs) if line_confs else 0.5

        # Drug matching
        match = match_drug(med.raw_name, DB_PATH)
        best  = match.best_match

        drug_match_score = best.score        if best else 0.0
        drug_match_type  = best.match_type   if best else "none"
        is_matched       = bool(best and match.catalog_match_status != "unverified_name")
        catalog_id       = best.catalog_id   if is_matched else ""
        generic_name     = best.generic_name if is_matched else ""
        brand_name       = (best.brand_names[0] if is_matched and best.brand_names else "")

        # Confidence scoring
        freq_norm = _normalise_freq(med.frequency_raw or "")
        conf_result = score_item(
            ocr_confidence   = ocr_conf,
            drug_match_score = drug_match_score,
            drug_match_type  = drug_match_type,
            ocr_text         = med.raw_name,
            llm_name         = med.raw_name,
            strength         = med.strength or "",
            frequency        = freq_norm,
            formulation      = med.formulation or "",
            extra_flags      = ([match.safety_flag] if match.safety_flag else None),
        )

        # Collect uncertainty bboxes from low-conf source lines
        uncertainty_bboxes = [
            ocr_result.lines[i].bbox
            for i in med.source_line_ids
            if 0 <= i < len(ocr_result.lines)
            and ocr_result.lines[i].confidence < 0.70
        ]

        item = {
            "id":                       item_id,
            "scan_id":                  scan_id,
            "prescription_id":          None,
            "ocr_raw_line":             med.raw_name,
            "source_line_ids_json":     json.dumps(med.source_line_ids),
            "uncertainty_bboxes_json":  json.dumps(uncertainty_bboxes),
            "drug_catalog_id":          catalog_id,
            "brand_name":               brand_name,
            "generic_name":             generic_name,
            "strength":                 med.strength or "",
            "formulation":              med.formulation or "",
            "route":                    med.route or "",
            "prescribed_dose":          med.prescribed_dose or "",
            "frequency_raw":            med.frequency_raw or "",
            "frequency_normalized":     freq_norm,
            "timing":                   med.timing or "",
            "duration":                 med.duration or "",
            "special_instructions":     med.special_instructions or "",
            "confidence_score":         conf_result.overall,
            "confidence_breakdown_json":json.dumps(conf_result.breakdown),
            "catalog_match_status":     match.catalog_match_status,
            "verification_status":      _verify_status(conf_result),
            "safety_flags_json":        json.dumps(conf_result.safety_flags),
            "source_references_json":   json.dumps(
                [{"catalog_id": catalog_id, "generic_name": generic_name}] if catalog_id else []
            ),
            "verified_explanation_json": json.dumps({}),
            "sort_order":               sort_idx,
            # UI-friendly extras (not stored in DB directly)
            "top_candidates": [
                {
                    "catalog_id":   c.catalog_id,
                    "generic_name": c.generic_name,
                    "brand_names":  c.brand_names,
                    "score":        c.score,
                    "match_type":   c.match_type,
                }
                for c in match.top_candidates
            ],
        }
        items.append(item)
        scan_confs.append(conf_result.overall)

    overall_conf = round(sum(scan_confs) / len(scan_confs), 3) if scan_confs else 0.0

    # ── 9. Persist ───────────────────────────────────────────────────────── #
    _persist_scan(
        scan_id       = scan_id,
        patient_id    = patient_id,
        document_id   = document_id,
        image_path    = image_path,
        quality       = quality,
        prep          = prep,
        ocr_result    = ocr_result,
        extracted     = extracted,
        items         = items,
        overall_conf  = overall_conf,
        actor_user_id = actor_user_id,
    )

    return {
        "scan_id":            scan_id,
        "patient_id":         patient_id,
        "quality":            quality,
        "ocr_lines":          [
            {
                "line_id":    l.line_id,
                "text":       l.text,
                "confidence": l.confidence,
                "bbox":       l.bbox,
                "engine":     l.engine,
            }
            for l in ocr_result.lines
        ],
        "extracted": {
            "doctor_name":        extracted.doctor_name,
            "doctor_registration":extracted.doctor_registration,
            "clinic_name":        extracted.clinic_name,
            "prescription_date":  extracted.prescription_date,
        },
        "items":              items,
        "overall_confidence": overall_conf,
        "extraction_status":  extraction_status,
        "verification_status":"pending_review",
        "errors":             errors,
    }


def _persist_scan(
    scan_id, patient_id, document_id, image_path, quality, prep,
    ocr_result, extracted, items, overall_conf, actor_user_id,
):
    import sqlite3
    import hashlib

    with open(image_path, "rb") as f:
        image_hash = hashlib.sha256(f.read()).hexdigest()

    ts = now_iso()
    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.execute("PRAGMA foreign_keys = ON;")

        conn.execute(
            """INSERT OR IGNORE INTO prescription_scans
               (id, patient_id, document_id, image_hash, preprocessed_path,
                quality_score, quality_metrics_json,
                doctor_name, doctor_registration_no, clinic_name, prescription_date,
                ocr_raw_text, ocr_lines_json, overall_confidence,
                verification_status, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                scan_id,
                patient_id,
                document_id,
                image_hash,
                prep["preprocessed_path"],
                quality["final_score"],
                json.dumps({k: quality.get(k) for k in
                            ["blur_score","brightness_score","resolution_score","resolution"]}),
                extracted.doctor_name or "",
                extracted.doctor_registration or "",
                extracted.clinic_name or "",
                extracted.prescription_date or "",
                ocr_result.full_text,
                json.dumps([
                    {"line_id": l.line_id, "text": l.text,
                     "confidence": l.confidence, "bbox": l.bbox, "engine": l.engine}
                    for l in ocr_result.lines
                ]),
                overall_conf,
                "pending_review",
                ts,
                ts,
            ),
        )

        for item in items:
            conn.execute(
                """INSERT OR IGNORE INTO prescription_scan_items
                   (id, scan_id, prescription_id, ocr_raw_line,
                    source_line_ids_json, uncertainty_bboxes_json,
                    drug_catalog_id, brand_name, generic_name,
                    strength, formulation, route, prescribed_dose,
                    frequency_raw, frequency_normalized, timing,
                    duration, special_instructions,
                    confidence_score, confidence_breakdown_json,
                    verification_status, safety_flags_json,
                    source_references_json, verified_explanation_json,
                    sort_order, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    item["id"], item["scan_id"], item["prescription_id"],
                    item["ocr_raw_line"], item["source_line_ids_json"],
                    item["uncertainty_bboxes_json"], item["drug_catalog_id"],
                    item["brand_name"], item["generic_name"],
                    item["strength"], item["formulation"], item["route"],
                    item["prescribed_dose"], item["frequency_raw"],
                    item["frequency_normalized"], item["timing"],
                    item["duration"], item["special_instructions"],
                    item["confidence_score"], item["confidence_breakdown_json"],
                    item["verification_status"], item["safety_flags_json"],
                    item["source_references_json"], item["verified_explanation_json"],
                    item["sort_order"], ts, ts,
                ),
            )

        # Audit log
        conn.execute(
            """INSERT INTO security_audit_logs
               (id, actor_id, actor_role, patient_id, action,
                resource_type, resource_id, outcome, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (uuid.uuid4().hex, actor_user_id, "patient",
             patient_id, "prescription_scan_created",
             "prescription_scans", scan_id, "allowed", ts),
        )

        conn.commit()
        conn.close()
        logger.info("scan_persisted scan_id=%s items=%d", scan_id, len(items))
    except Exception as exc:
        logger.error("scan_persist_error scan_id=%s error=%s", scan_id, exc)


# ── Helpers ──────────────────────────────────────────────────────────────── #

_FREQ_ALIASES = {
    "od": "Once daily", "once daily": "Once daily", "daily": "Once daily",
    "qd": "Once daily", "1-0-0": "Once daily", "0-0-1": "Once daily",
    "bd": "Twice daily", "bid": "Twice daily", "1-0-1": "Twice daily",
    "twice daily": "Twice daily",
    "tds": "Three times daily", "tid": "Three times daily",
    "thrice daily": "Three times daily", "1-1-1": "Three times daily",
    "qid": "Four times daily", "qds": "Four times daily",
    "every 6 hours": "Four times daily",
    "sos": "As needed", "prn": "As needed", "as needed": "As needed",
    "stat": "Immediately", "immediately": "Immediately",
    "hs": "At bedtime", "at bedtime": "At bedtime",
}


def _normalise_freq(raw: str) -> str:
    if not raw:
        return ""
    return _FREQ_ALIASES.get(raw.strip().lower(), raw.strip())


def _verify_status(conf) -> str:
    if conf.level == "low" or "UNVERIFIED_NAME" in conf.safety_flags:
        return "needs_clinician_verification"
    if conf.level == "medium":
        return "pending_review"
    return "pending_review"
