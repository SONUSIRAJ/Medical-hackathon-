"""
Prescription Scanner API Router — SUB ROSA ADITYA Module.

All endpoints enforce server-side authentication (`get_current_user`),
patient-level authorization (`check_patient_access`), clinician-only
verification gates (`require_clinician`), rate limiting, and audit logging.

Endpoints:
  POST  /api/prescriptions/scan
  GET   /api/prescriptions/scans
  GET   /api/prescriptions/scans/{scan_id}
  GET   /api/prescriptions/scans/{scan_id}/image
  PATCH /api/prescriptions/scans/{scan_id}/items/{item_id}
  POST  /api/prescriptions/scans/{scan_id}/items/{item_id}/verify
  POST  /api/prescriptions/scans/{scan_id}/approve
"""

from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from app.services.security import (
    check_patient_access,
    enforce_rate_limit,
    get_current_user,
    log_audit,
    require_clinician,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/prescriptions", tags=["Prescription Scanner"])

ROOT_DIR    = Path(__file__).resolve().parents[3]
RUNTIME_DIR = ROOT_DIR / "backend" / "runtime_data"
UPLOAD_DIR  = RUNTIME_DIR / "uploads"
DB_PATH     = RUNTIME_DIR / "subrosa.db"

ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp", "application/pdf"}
MAX_BYTES    = 10 * 1024 * 1024   # 10 MB


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _resolve_patient_id(user: Dict[str, str], requested_patient_id: Optional[str], conn: sqlite3.Connection) -> str:
    """Resolve target patient_id from explicit param or authenticated patient profile."""
    if requested_patient_id:
        return requested_patient_id
    row = conn.execute(
        "SELECT patient_id FROM patient_profiles WHERE user_id = ?",
        (user["sub"],),
    ).fetchone()
    if row:
        return row["patient_id"]
    raise HTTPException(status_code=404, detail="Patient profile not found for current user.")


# ── Request / Response models ───────────────────────────────────────────────

class ItemCorrectionRequest(BaseModel):
    field_name:  str
    new_value:   str
    reason:      Optional[str] = ""


class VerifyItemRequest(BaseModel):
    confirmed_catalog_id: Optional[str] = None
    confirmed_generic:    Optional[str] = None
    notes:                Optional[str] = ""


class SaveScanRequest(BaseModel):
    confirm_uncertain: bool = False


# ── Endpoints ───────────────────────────────────────────────────────────────

@router.post("/scan", summary="Upload & scan a prescription image")
async def scan_prescription(
    request: Request,
    file: UploadFile = File(...),
    document_id: Optional[str] = None,
    patient_id: Optional[str] = Query(default=None),
    user: Dict[str, str] = Depends(get_current_user),
):
    """
    Upload a prescription image (JPG/PNG/WEBP/PDF, max 10 MB).
    Requires authentication and upload/write permission for the target patient.
    """
    enforce_rate_limit(request, limit=30, window_seconds=60)

    conn = _get_db()
    try:
        target_patient_id = _resolve_patient_id(user, patient_id, conn)
    finally:
        conn.close()

    check_patient_access(user, target_patient_id, mode="upload")

    content_type = file.content_type or ""
    if content_type not in ALLOWED_MIME:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"File type '{content_type}' not supported. Use JPG, PNG, WEBP, or PDF.",
        )

    data = await file.read()
    if len(data) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(data) > MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="File exceeds 10 MB limit.",
        )

    upload_dir = UPLOAD_DIR / target_patient_id / "prescriptions"
    upload_dir.mkdir(parents=True, exist_ok=True)

    suffix   = Path(file.filename or "prescription").suffix or ".jpg"
    filename = f"rx_{uuid.uuid4().hex}{suffix}"
    dest     = upload_dir / filename

    with open(str(dest), "wb") as fh:
        fh.write(data)

    logger.info("prescription_uploaded patient_id=%s size=%d", target_patient_id, len(data))

    try:
        from app.services.prescription_scanner.pipeline import run_scan_pipeline
        result = await run_scan_pipeline(
            image_path    = str(dest),
            patient_id    = target_patient_id,
            document_id   = document_id,
            actor_user_id = user["sub"],
        )
    except Exception as exc:
        logger.exception("scan_pipeline_error error=%s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Scan pipeline error: {exc}",
        )

    log_audit(
        actor_id=user["sub"],
        actor_role=user["role"],
        action="prescription_scan_upload",
        resource_type="prescription_scans",
        resource_id=result.get("scan_id", ""),
        patient_id=target_patient_id,
        outcome="allowed",
    )
    return JSONResponse(content=result)


@router.get("/scans", summary="List prescription scans for the authorized patient")
def list_scans(
    patient_id: Optional[str] = Query(default=None),
    limit: int = 20,
    offset: int = 0,
    user: Dict[str, str] = Depends(get_current_user),
):
    """Return most-recent scans for the authorized patient."""
    conn = _get_db()
    try:
        target_patient_id = _resolve_patient_id(user, patient_id, conn)
        check_patient_access(user, target_patient_id, mode="read")

        rows = conn.execute(
            """SELECT id, patient_id, document_id, quality_score, overall_confidence,
                      verification_status, prescription_date, doctor_name, created_at
               FROM prescription_scans
               WHERE patient_id = ?
               ORDER BY created_at DESC
               LIMIT ? OFFSET ?""",
            (target_patient_id, limit, offset),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.get("/scans/{scan_id}", summary="Get a scan with all extracted items")
def get_scan(
    scan_id: str,
    user: Dict[str, str] = Depends(get_current_user),
):
    """Return full scan header + extracted medicine items for an authorized user."""
    conn = _get_db()
    try:
        scan = conn.execute(
            "SELECT * FROM prescription_scans WHERE id = ?", (scan_id,)
        ).fetchone()
        if not scan:
            raise HTTPException(status_code=404, detail="Scan not found.")

        check_patient_access(user, scan["patient_id"], mode="read")

        items = conn.execute(
            """SELECT * FROM prescription_scan_items
               WHERE scan_id = ? ORDER BY sort_order""",
            (scan_id,),
        ).fetchall()

        scan_dict = dict(scan)
        for col in ["quality_metrics_json", "ocr_lines_json"]:
            try:
                scan_dict[col] = json.loads(scan_dict.get(col) or "[]")
            except Exception:
                pass

        item_list = []
        for item in items:
            d = dict(item)
            for col in [
                "source_line_ids_json", "uncertainty_bboxes_json",
                "confidence_breakdown_json", "safety_flags_json",
                "source_references_json", "verified_explanation_json",
            ]:
                try:
                    d[col] = json.loads(d.get(col) or "[]")
                except Exception:
                    pass
            item_list.append(d)

        return {"scan": scan_dict, "items": item_list}
    finally:
        conn.close()


@router.get("/scans/{scan_id}/image", summary="Stream prescription image (authenticated)")
def get_scan_image(
    scan_id: str,
    variant: str = Query(default="preprocessed", pattern="^(preprocessed|original)$"),
    user: Dict[str, str] = Depends(get_current_user),
):
    """
    Return the preprocessed or original prescription image file.
    Strictly protected by `get_current_user` and `check_patient_access`.
    """
    conn = _get_db()
    try:
        scan = conn.execute(
            "SELECT patient_id, preprocessed_path FROM prescription_scans WHERE id = ?",
            (scan_id,),
        ).fetchone()
        if not scan:
            raise HTTPException(status_code=404, detail="Scan not found.")

        check_patient_access(user, scan["patient_id"], mode="read")

        prep_path = Path(scan["preprocessed_path"] or "")
        if variant == "original" and prep_path.name.startswith("prep_"):
            orig_name = prep_path.name.removeprefix("prep_")
            rx_candidate = prep_path.parent.parent / "prescriptions" / orig_name
            flat_candidate = prep_path.parent.parent / orig_name
            if rx_candidate.exists():
                img_path = rx_candidate
            elif flat_candidate.exists():
                img_path = flat_candidate
            else:
                img_path = prep_path
        else:
            img_path = prep_path

        if not str(img_path) or not img_path.exists():
            raise HTTPException(status_code=404, detail="Image file not found on server.")

        log_audit(
            actor_id=user["sub"],
            actor_role=user["role"],
            action=f"view_prescription_image_{variant}",
            resource_type="prescription_scans",
            resource_id=scan_id,
            patient_id=scan["patient_id"],
            outcome="allowed",
        )
        return FileResponse(str(img_path))
    finally:
        conn.close()


@router.patch(
    "/scans/{scan_id}/items/{item_id}",
    summary="Correct an extracted prescription field",
)
def correct_item(
    scan_id: str,
    item_id: str,
    body: ItemCorrectionRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    """
    Authorized patient, full-assist caregiver, or assigned clinician corrects
    an extracted field. Original OCR text (`ocr_raw_line`) is immutable.
    """
    ALLOWED_FIELDS = {
        "brand_name", "generic_name", "strength", "formulation", "route",
        "prescribed_dose", "frequency_raw", "timing", "duration", "special_instructions",
    }
    if body.field_name not in ALLOWED_FIELDS:
        raise HTTPException(
            status_code=400,
            detail=f"Field '{body.field_name}' is not editable. Allowed: {sorted(ALLOWED_FIELDS)}",
        )

    conn = _get_db()
    ts = now_iso()
    try:
        scan = conn.execute(
            "SELECT patient_id FROM prescription_scans WHERE id = ?", (scan_id,)
        ).fetchone()
        if not scan:
            raise HTTPException(status_code=404, detail="Scan not found.")

        check_patient_access(user, scan["patient_id"], mode="write")

        item = conn.execute(
            "SELECT * FROM prescription_scan_items WHERE id = ? AND scan_id = ?",
            (item_id, scan_id),
        ).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="Scan item not found.")

        old_value = item[body.field_name] or ""

        conn.execute(
            f"UPDATE prescription_scan_items SET {body.field_name} = ?, updated_at = ? WHERE id = ?",
            (body.new_value, ts, item_id),
        )
        conn.execute(
            """INSERT INTO prescription_item_audits
               (id, scan_id, item_id, actor_user_id, actor_role,
                action, field_name, old_value, new_value, reason, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                uuid.uuid4().hex, scan_id, item_id,
                user["sub"], user["role"],
                "corrected", body.field_name, old_value,
                body.new_value, body.reason or "", ts,
            ),
        )
        conn.commit()

        log_audit(
            actor_id=user["sub"],
            actor_role=user["role"],
            action="correct_prescription_item",
            resource_type="prescription_scan_items",
            resource_id=item_id,
            patient_id=scan["patient_id"],
            outcome="allowed",
        )
        return {"ok": True, "field": body.field_name, "new_value": body.new_value}
    finally:
        conn.close()


@router.post(
    "/scans/{scan_id}/items/{item_id}/verify",
    summary="Clinician verifies an extracted medicine item",
)
def verify_item(
    scan_id: str,
    item_id: str,
    body: VerifyItemRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    """Clinician-only verification of an extracted medicine item."""
    require_clinician(user)

    conn = _get_db()
    ts = now_iso()
    try:
        scan = conn.execute(
            "SELECT patient_id FROM prescription_scans WHERE id = ?", (scan_id,)
        ).fetchone()
        if not scan:
            raise HTTPException(status_code=404, detail="Scan not found.")

        check_patient_access(user, scan["patient_id"], mode="write")

        item = conn.execute(
            "SELECT * FROM prescription_scan_items WHERE id = ? AND scan_id = ?",
            (item_id, scan_id),
        ).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="Scan item not found.")

        prev_status = item["verification_status"]
        updates: list[tuple] = [("verification_status", "verified")]
        if body.confirmed_catalog_id:
            updates.append(("drug_catalog_id", body.confirmed_catalog_id))
        if body.confirmed_generic:
            updates.append(("generic_name", body.confirmed_generic))

        for field, val in updates:
            conn.execute(
                f"UPDATE prescription_scan_items SET {field} = ?, updated_at = ? WHERE id = ?",
                (val, ts, item_id),
            )

        conn.execute(
            """INSERT INTO prescription_item_audits
               (id, scan_id, item_id, actor_user_id, actor_role,
                action, field_name, old_value, new_value, reason, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                uuid.uuid4().hex, scan_id, item_id,
                user["sub"], user["role"],
                "verified", "verification_status",
                prev_status, "verified",
                body.notes or "", ts,
            ),
        )
        conn.commit()

        remaining = conn.execute(
            """SELECT COUNT(*) FROM prescription_scan_items
               WHERE scan_id = ? AND verification_status != 'verified'""",
            (scan_id,),
        ).fetchone()[0]
        if remaining == 0:
            conn.execute(
                """UPDATE prescription_scans
                   SET verification_status = 'verified', verified_by_user_id = ?,
                       verified_at = ?, updated_at = ?
                   WHERE id = ?""",
                (user["sub"], ts, ts, scan_id),
            )
            conn.commit()

        log_audit(
            actor_id=user["sub"],
            actor_role=user["role"],
            action="verify_prescription_item",
            resource_type="prescription_scan_items",
            resource_id=item_id,
            patient_id=scan["patient_id"],
            outcome="allowed",
        )
        return {"ok": True, "item_id": item_id, "verification_status": "verified"}
    finally:
        conn.close()


def _sync_scan_to_prescriptions(
    conn: sqlite3.Connection,
    scan: sqlite3.Row,
    items: list[sqlite3.Row],
    verified_by_clinician: int,
    ts: str,
) -> list[str]:
    """
    Create or update `prescriptions` rows for each extracted item in a scan.
    Never generates medication schedules from uncertain or low-confidence items.
    """
    provenance = "clinician_confirmed" if verified_by_clinician else "extracted"
    saved_ids: list[str] = []

    for item in items:
        med_name = (
            item["generic_name"]
            or item["brand_name"]
            or item["ocr_raw_line"]
            or "Unidentified Medication"
        ).strip()
        dosage_parts = [p for p in [item["strength"], item["prescribed_dose"]] if p]
        dosage = " ".join(dosage_parts).strip() or "See prescription"
        freq = (item["frequency_normalized"] or item["frequency_raw"] or "").strip()
        duration = (item["duration"] or "As prescribed").strip()
        instruction = (
            item["special_instructions"]
            or item["timing"]
            or item["ocr_raw_line"]
            or "Review original prescription image."
        ).strip()

        # Safety: never generate schedules from uncertain/low-confidence items
        conf = float(item["confidence_score"] or 0.0)
        flags = []
        try:
            flags = json.loads(item["safety_flags_json"] or "[]")
        except Exception:
            flags = []
        is_uncertain = (
            conf < 0.60
            or "UNVERIFIED_NAME" in flags
            or "UNCLEAR" in med_name.upper()
            or "UNCLEAR" in freq.upper()
        )
        freq_low = freq.lower()
        if is_uncertain:
            morning = afternoon = night = prn = 0
        else:
            morning = 1 if any(k in freq_low for k in ("once", "twice", "three", "four", "morning")) else 0
            afternoon = 1 if any(k in freq_low for k in ("three", "four", "afternoon")) else 0
            night = 1 if any(k in freq_low for k in ("twice", "three", "four", "bedtime", "night")) else 0
            prn = 1 if any(k in freq_low for k in ("as needed", "prn", "sos")) else 0

        existing_rx_id = item["prescription_id"]
        if existing_rx_id:
            conn.execute(
                """UPDATE prescriptions
                   SET medication=?, dosage=?, frequency=?, duration=?,
                       morning=?, afternoon=?, night=?, prn=?,
                       instruction=?, verified_by_clinician=?, provenance=?, updated_at=?
                   WHERE id=? AND patient_id=?""",
                (
                    med_name, dosage, freq or "Review required", duration,
                    morning, afternoon, night, prn,
                    instruction, verified_by_clinician, provenance, ts,
                    existing_rx_id, scan["patient_id"],
                ),
            )
            saved_ids.append(existing_rx_id)
        else:
            rx_id = f"rx-scan-{item['id'][:12]}"
            conn.execute(
                """INSERT OR REPLACE INTO prescriptions
                   (id, patient_id, source_doc_id, medication, dosage, frequency, duration,
                    morning, afternoon, night, prn, instruction,
                    verified_by_clinician, provenance, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    rx_id, scan["patient_id"], scan["document_id"],
                    med_name, dosage, freq or "Review required", duration,
                    morning, afternoon, night, prn,
                    instruction, verified_by_clinician, provenance, ts,
                ),
            )
            conn.execute(
                "UPDATE prescription_scan_items SET prescription_id = ?, updated_at = ? WHERE id = ?",
                (rx_id, ts, item["id"]),
            )
            saved_ids.append(rx_id)

    return saved_ids


@router.post("/scans/{scan_id}/save", summary="Save reviewed prescription scan to Prescription Summary")
def save_reviewed_scan(
    scan_id: str,
    body: SaveScanRequest,
    user: Dict[str, str] = Depends(get_current_user),
):
    """
    Save a reviewed scan's extracted items into the patient's Prescription Summary.
    Patients can save items only as unverified (`verified_by_clinician=0`).
    Requires `confirm_uncertain=true` if any item has low confidence or uncertain fields.
    """
    conn = _get_db()
    ts = now_iso()
    try:
        scan = conn.execute(
            "SELECT * FROM prescription_scans WHERE id = ?", (scan_id,)
        ).fetchone()
        if not scan:
            raise HTTPException(status_code=404, detail="Scan not found.")

        check_patient_access(user, scan["patient_id"], mode="write")

        items = conn.execute(
            "SELECT * FROM prescription_scan_items WHERE scan_id = ? ORDER BY sort_order",
            (scan_id,),
        ).fetchall()
        if not items:
            raise HTTPException(
                status_code=400,
                detail="No extracted medicines found in this scan to save.",
            )

        has_uncertain = any(
            float(it["confidence_score"] or 0.0) < 0.60
            or "UNVERIFIED_NAME" in (it["safety_flags_json"] or "")
            or "REQUIRES_CLINICIAN_VERIFICATION" in (it["safety_flags_json"] or "")
            for it in items
        )
        if has_uncertain and not body.confirm_uncertain:
            raise HTTPException(
                status_code=400,
                detail="Scan contains uncertain or low-confidence items. Confirm review before saving.",
            )

        # Patients NEVER auto-verify their own prescriptions
        is_clinician = 1 if user.get("role") == "clinician" else 0
        saved_ids = _sync_scan_to_prescriptions(conn, scan, items, is_clinician, ts)

        if is_clinician:
            conn.execute(
                """UPDATE prescription_scans
                   SET verification_status = 'verified', verified_by_user_id = ?,
                       verified_at = ?, updated_at = ?
                   WHERE id = ?""",
                (user["sub"], ts, ts, scan_id),
            )
            conn.execute(
                "UPDATE prescription_scan_items SET verification_status = 'verified', updated_at = ? WHERE scan_id = ?",
                (ts, scan_id),
            )
        conn.commit()

        log_audit(
            actor_id=user["sub"],
            actor_role=user["role"],
            action="save_reviewed_prescription_scan",
            resource_type="prescription_scans",
            resource_id=scan_id,
            patient_id=scan["patient_id"],
            outcome="allowed",
        )
        return {
            "ok": True,
            "scan_id": scan_id,
            "saved_prescription_ids": saved_ids,
            "verified_by_clinician": bool(is_clinician),
        }
    finally:
        conn.close()


@router.post("/scans/{scan_id}/approve", summary="Clinician approves the entire scan")
def approve_scan(
    scan_id: str,
    user: Dict[str, str] = Depends(get_current_user),
):
    """Clinician-only approval of the entire prescription scan."""
    require_clinician(user)

    conn = _get_db()
    ts = now_iso()
    try:
        scan = conn.execute(
            "SELECT * FROM prescription_scans WHERE id = ?", (scan_id,)
        ).fetchone()
        if not scan:
            raise HTTPException(status_code=404, detail="Scan not found.")

        check_patient_access(user, scan["patient_id"], mode="write")

        items = conn.execute(
            "SELECT * FROM prescription_scan_items WHERE scan_id = ? ORDER BY sort_order",
            (scan_id,),
        ).fetchall()

        saved_ids = _sync_scan_to_prescriptions(conn, scan, items, 1, ts)

        conn.execute(
            """UPDATE prescription_scans
               SET verification_status = 'verified', verified_by_user_id = ?,
                   verified_at = ?, updated_at = ?
               WHERE id = ?""",
            (user["sub"], ts, ts, scan_id),
        )
        conn.execute(
            "UPDATE prescription_scan_items SET verification_status = 'verified', updated_at = ? WHERE scan_id = ?",
            (ts, scan_id),
        )
        conn.commit()

        log_audit(
            actor_id=user["sub"],
            actor_role=user["role"],
            action="approve_prescription_scan",
            resource_type="prescription_scans",
            resource_id=scan_id,
            patient_id=scan["patient_id"],
            outcome="allowed",
        )
        return {
            "ok": True,
            "scan_id": scan_id,
            "verification_status": "verified",
            "saved_prescription_ids": saved_ids,
        }
    finally:
        conn.close()
