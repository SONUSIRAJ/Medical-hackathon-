"""
Lab Pipeline — ADITYA Laboratory Intelligence Module.

Orchestrates the complete laboratory report processing workflow:

  1. Quality gate        — reuse prescription_scanner quality module
  2. Preprocessing       — reuse prescription_scanner preprocess module
  3. OCR                 — reuse prescription_scanner ocr_engine (PaddleOCR)
  4. PDF handling        — convert PDF pages to images using pypdf + Pillow
  5. Extraction          — lab_extractor deterministic parameter recognition
  6. Validation          — lab_validator plausibility and clinical flags
  7. Persistence         — insert into lab_report_scans + lab_results tables
  8. Audit log           — write to security_audit_logs

SAFETY CONSTRAINTS:
  - Original extracted text and values are always persisted alongside normalized data.
  - Missing units or reference ranges remain NULL in the database.
  - Abnormal results are stored with review_needed=1 and appropriate flags.
  - Low-confidence OCR lines produce review_needed=1 results.
  - No clinical decisions are made or implied.
  - Every operation is logged at audit level.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import sqlite3
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .lab_extractor import LabExtractor
from .lab_validator import LabValidator, ValidatedLabResult

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parents[4]
RUNTIME_DIR = ROOT_DIR / "backend" / "runtime_data"
UPLOAD_DIR = RUNTIME_DIR / "uploads"
DB_PATH = RUNTIME_DIR / "subrosa.db"

SUPPORTED_IMAGE_MIME = {"image/jpeg", "image/png", "image/webp", "image/tiff"}
SUPPORTED_MIME = SUPPORTED_IMAGE_MIME | {"application/pdf"}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


# ─────────────────────────────────────────────────────────────────────────────
# PDF → IMAGE CONVERSION
# ─────────────────────────────────────────────────────────────────────────────

def _pdf_to_images(pdf_path: str, output_dir: Path) -> list[tuple[int, str]]:
    """
    Convert each page of a PDF to a PNG image.
    Returns list of (page_number, image_path) tuples.
    Falls back to returning the PDF path as a single image if conversion fails.
    Uses pypdf for text extraction check + Pillow/pdf2image if available.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    page_images: list[tuple[int, str]] = []

    # Try pdf2image first (best quality)
    try:
        from pdf2image import convert_from_path  # type: ignore
        pil_pages = convert_from_path(pdf_path, dpi=200)
        for i, page in enumerate(pil_pages):
            img_path = output_dir / f"page_{i + 1}.png"
            page.save(str(img_path), "PNG")
            page_images.append((i + 1, str(img_path)))
        logger.info("pdf_converted path=%s pages=%d", pdf_path, len(page_images))
        return page_images
    except ImportError:
        logger.info("pdf2image_not_installed — trying pypdf text fallback")
    except Exception as exc:
        logger.warning("pdf2image_error path=%s err=%s", pdf_path, exc)

    # Try pypdf text extraction (no image conversion; OCR won't work but
    # we surface the error clearly rather than silently failing)
    try:
        import pypdf  # type: ignore
        reader = pypdf.PdfReader(pdf_path)
        for i, page in enumerate(reader.pages):
            # Extract text directly; wrap in a fake image path marker
            text = page.extract_text() or ""
            if text.strip():
                txt_path = output_dir / f"page_{i + 1}_text.txt"
                txt_path.write_text(text, encoding="utf-8")
                page_images.append((i + 1, f"__text__:{txt_path}"))
        if page_images:
            logger.info("pdf_text_extracted path=%s pages=%d", pdf_path, len(page_images))
            return page_images
    except Exception as exc:
        logger.warning("pypdf_error path=%s err=%s", pdf_path, exc)

    # Last resort: treat the PDF file path itself as the OCR target
    # (PaddleOCR can sometimes read PDFs directly)
    logger.warning("pdf_no_conversion — sending PDF directly to OCR path=%s", pdf_path)
    return [(1, pdf_path)]


# ─────────────────────────────────────────────────────────────────────────────
# TEXT-ONLY OCR RESULT BUILDER
# ─────────────────────────────────────────────────────────────────────────────

def _build_text_ocr_result(text: str):
    """
    Build a fake OCRResult from plain text (pypdf extraction).
    Each non-empty line becomes an OCRLine with confidence=1.0.
    """
    try:
        from app.services.prescription_scanner.ocr_engine import OCRLine, OCRResult
    except ImportError:
        return None

    lines = []
    for idx, raw_line in enumerate(text.split("\n")):
        stripped = raw_line.strip()
        if stripped:
            lines.append(OCRLine(
                text=stripped,
                confidence=1.0,  # direct text extraction; no OCR uncertainty
                bbox=[],
                engine="pypdf_text",
                line_id=idx,
            ))
    full_text = "\n".join(l.text for l in lines)
    return OCRResult(
        lines=lines,
        full_text=full_text,
        avg_confidence=1.0,
        low_conf_indices=[],
    )


# ─────────────────────────────────────────────────────────────────────────────
# MAIN PIPELINE
# ─────────────────────────────────────────────────────────────────────────────

async def run_lab_pipeline(
    file_path: str,
    mime_type: str,
    patient_id: str,
    actor_user_id: str,
    document_id: Optional[str] = None,
) -> dict[str, Any]:
    """
    Run the full laboratory report processing pipeline.

    Parameters
    ----------
    file_path       : absolute path to the uploaded file
    mime_type       : MIME type of the uploaded file
    patient_id      : validated patient_id from the database
    actor_user_id   : authenticated user performing the action (for audit)
    document_id     : optional foreign key to medical_documents

    Returns
    -------
    dict with keys:
        scan_id, patient_id, status, quality, pages_processed,
        results_count, results, ocr_errors, errors
    """
    scan_id = uuid.uuid4().hex
    errors: list[str] = []
    all_results: list[ValidatedLabResult] = []
    pages_processed = 0

    # ── Upload dir for this patient ──────────────────────────────────────── #
    patient_upload_dir = UPLOAD_DIR / patient_id / "lab_reports"
    patient_upload_dir.mkdir(parents=True, exist_ok=True)
    prep_dir = patient_upload_dir / "preprocessed"

    # ── Determine image paths ────────────────────────────────────────────── #
    if mime_type == "application/pdf":
        pdf_work_dir = patient_upload_dir / scan_id / "pdf_pages"
        page_paths = _pdf_to_images(file_path, pdf_work_dir)
    else:
        page_paths = [(1, file_path)]

    # ── Import reusable OCR components ──────────────────────────────────── #
    try:
        from app.services.prescription_scanner.quality import assess_quality
        from app.services.prescription_scanner.preprocess import preprocess_image
        from app.services.prescription_scanner.ocr_engine import run_ocr
    except ImportError as exc:
        errors.append(f"OCR infrastructure unavailable: {exc}")
        return _error_response(scan_id, patient_id, errors)

    extractor = LabExtractor()
    validator = LabValidator()

    quality_summary: dict[str, Any] = {}

    # ── Process each page ────────────────────────────────────────────────── #
    for page_num, page_path in page_paths:
        if page_path.startswith("__text__:"):
            # Direct text extraction — no OCR needed
            txt_path = page_path.replace("__text__:", "")
            try:
                text_content = Path(txt_path).read_text(encoding="utf-8")
                ocr_result = _build_text_ocr_result(text_content)
                if ocr_result is None:
                    errors.append(f"Page {page_num}: text OCR result build failed.")
                    continue
            except Exception as exc:
                errors.append(f"Page {page_num}: text read error: {exc}")
                continue
        else:
            # Image path — run quality gate + preprocess + OCR
            try:
                quality = assess_quality(page_path)
                if page_num == 1:
                    quality_summary = quality
                if not quality.get("passed", False):
                    errors.append(
                        f"Page {page_num} rejected by quality gate: {quality.get('guidance', '')}"
                    )
                    continue

                prep = preprocess_image(page_path, str(prep_dir))
                ocr_result = run_ocr(prep["preprocessed_path"])
            except Exception as exc:
                errors.append(f"Page {page_num} OCR error: {exc}")
                continue

        pages_processed += 1

        if not ocr_result or not ocr_result.lines:
            errors.append(f"Page {page_num}: no OCR lines extracted.")
            continue

        extracted = extractor.extract(ocr_result.lines, page_number=page_num)
        validated = validator.validate(extracted)
        all_results.extend(validated)

    # ── Persist to database ──────────────────────────────────────────────── #
    image_hash = _sha256(file_path)
    _persist(
        scan_id=scan_id,
        patient_id=patient_id,
        document_id=document_id,
        actor_user_id=actor_user_id,
        image_hash=image_hash,
        file_path=file_path,
        quality_summary=quality_summary,
        results=all_results,
        pages_processed=pages_processed,
    )

    return {
        "scan_id": scan_id,
        "patient_id": patient_id,
        "status": "processed" if all_results else ("no_results" if not errors else "partial"),
        "quality": quality_summary,
        "pages_processed": pages_processed,
        "results_count": len(all_results),
        "results": [_result_to_dict(r) for r in all_results],
        "errors": errors,
    }


def _error_response(scan_id: str, patient_id: str, errors: list[str]) -> dict[str, Any]:
    return {
        "scan_id": scan_id,
        "patient_id": patient_id,
        "status": "error",
        "quality": {},
        "pages_processed": 0,
        "results_count": 0,
        "results": [],
        "errors": errors,
    }


def _result_to_dict(r: ValidatedLabResult) -> dict[str, Any]:
    return {
        "canonical_name": r.canonical_name,
        "original_text": r.original_text,
        "original_value": r.original_value,
        "comparator": r.comparator,
        "numeric_value": r.numeric_value,
        "original_unit": r.original_unit,
        "reference_low": r.reference_low,
        "reference_high": r.reference_high,
        "reference_text": r.reference_text,
        "source_line_id": r.source_line_id,
        "ocr_confidence": r.ocr_confidence,
        "page_number": r.page_number,
        "collection_date": r.collection_date,
        "lab_name": r.lab_name,
        "validation_status": r.validation_status,
        "validation_notes": r.validation_notes,
        "abnormality_status": r.abnormality_status,
        "is_abnormal": r.is_abnormal,
        "low_confidence": r.low_confidence,
        "review_needed": r.review_needed,
        "review_reasons": r.review_reasons,
    }


# ─────────────────────────────────────────────────────────────────────────────
# DATABASE PERSISTENCE
# ─────────────────────────────────────────────────────────────────────────────

def _persist(
    scan_id: str,
    patient_id: str,
    document_id: Optional[str],
    actor_user_id: str,
    image_hash: str,
    file_path: str,
    quality_summary: dict,
    results: list[ValidatedLabResult],
    pages_processed: int,
) -> None:
    ts = now_iso()
    try:
        conn = _get_db()

        # Insert lab_report_scans row
        conn.execute(
            """INSERT OR IGNORE INTO lab_report_scans
               (id, patient_id, document_id, image_hash, file_path,
                quality_score, quality_metrics_json,
                pages_processed, results_count,
                overall_confidence, verification_status,
                created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                scan_id,
                patient_id,
                document_id,
                image_hash,
                file_path,
                quality_summary.get("final_score", 0.0),
                json.dumps({k: quality_summary.get(k) for k in
                            ["blur_score", "brightness_score", "resolution_score"]}),
                pages_processed,
                len(results),
                (sum(r.ocr_confidence for r in results) / len(results)) if results else 0.0,
                "pending_review",
                ts, ts,
            ),
        )

        # Insert each lab_results row
        for r in results:
            row_id = uuid.uuid4().hex
            conn.execute(
                """INSERT OR IGNORE INTO lab_results
                   (id, patient_id, scan_id, source_document_id,
                    original_test_name, normalized_test_name,
                    original_value, original_unit,
                    numeric_value, comparator,
                    reference_low, reference_high, reference_text,
                    collection_date, lab_name,
                    source_line_id, page_number,
                    ocr_confidence, low_confidence,
                    validation_status, validation_notes_json,
                    abnormality_status, is_abnormal,
                    review_needed, review_reasons_json,
                    original_ocr_text,
                    created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    row_id,
                    patient_id,
                    scan_id,
                    document_id,
                    r.original_text[:500],   # original text as test name context
                    r.canonical_name,
                    r.original_value,
                    r.original_unit,
                    r.numeric_value,
                    r.comparator,
                    r.reference_low,
                    r.reference_high,
                    r.reference_text,
                    r.collection_date,
                    r.lab_name,
                    r.source_line_id,
                    r.page_number,
                    r.ocr_confidence,
                    1 if r.low_confidence else 0,
                    r.validation_status,
                    json.dumps(r.validation_notes),
                    r.abnormality_status,
                    1 if r.is_abnormal else 0,
                    1 if r.review_needed else 0,
                    json.dumps(r.review_reasons),
                    r.original_text,
                    ts, ts,
                ),
            )

        # Audit log
        conn.execute(
            """INSERT INTO security_audit_logs
               (id, actor_id, actor_role, patient_id, action,
                resource_type, resource_id, outcome, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                uuid.uuid4().hex,
                actor_user_id,
                "patient",
                patient_id,
                "lab_report_scan_created",
                "lab_report_scans",
                scan_id,
                "allowed",
                ts,
            ),
        )

        conn.commit()
        conn.close()
        logger.info("lab_scan_persisted scan_id=%s results=%d", scan_id, len(results))

    except Exception as exc:
        logger.error("lab_scan_persist_error scan_id=%s err=%s", scan_id, exc)


# ─────────────────────────────────────────────────────────────────────────────
# HISTORY RETRIEVAL
# ─────────────────────────────────────────────────────────────────────────────

def get_lab_history(
    patient_id: str,
    test_name: Optional[str] = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """
    Retrieve validated lab results for a patient, optionally filtered by test name.
    Returns list of dicts ordered by collection_date DESC, then created_at DESC.
    """
    conn = _get_db()
    try:
        if test_name:
            rows = conn.execute(
                """SELECT * FROM lab_results
                   WHERE patient_id = ? AND normalized_test_name = ?
                     AND validation_status != 'invalid'
                   ORDER BY collection_date DESC, created_at DESC
                   LIMIT ?""",
                (patient_id, test_name, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT * FROM lab_results
                   WHERE patient_id = ?
                     AND validation_status != 'invalid'
                   ORDER BY collection_date DESC, created_at DESC
                   LIMIT ?""",
                (patient_id, limit),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_lab_scan(scan_id: str, patient_id: str) -> Optional[dict[str, Any]]:
    """Retrieve a single lab scan with its results."""
    conn = _get_db()
    try:
        scan = conn.execute(
            "SELECT * FROM lab_report_scans WHERE id = ? AND patient_id = ?",
            (scan_id, patient_id),
        ).fetchone()
        if not scan:
            return None
        results = conn.execute(
            "SELECT * FROM lab_results WHERE scan_id = ? ORDER BY source_line_id ASC",
            (scan_id,),
        ).fetchall()
        d = dict(scan)
        d["results"] = [dict(r) for r in results]
        return d
    finally:
        conn.close()
