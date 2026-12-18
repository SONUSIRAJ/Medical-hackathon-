"""
Lab Report API Router — ADITYA Laboratory Intelligence Module.

All endpoints enforce:
  - Server-side authentication (get_current_user)
  - Patient-level authorization (check_patient_access)
  - Clinician-only verification gates (require_clinician)
  - Rate limiting
  - Audit logging

Endpoints:
  POST  /api/labs/scan                             — Upload & process a lab report
  GET   /api/labs/scans                            — List scans for a patient
  GET   /api/labs/scans/{scan_id}                  — Get scan + results
  GET   /api/labs/results                          — List lab results (optionally by test)
  GET   /api/labs/results/{result_id}              — Get single result
  PATCH /api/labs/results/{result_id}              — Clinician note / correction
  POST  /api/labs/results/{result_id}/verify       — Clinician verification
  POST  /api/labs/scans/{scan_id}/approve          — Approve entire scan
  GET   /api/labs/results/history/{test_name}      — Trend / history for a test
"""

from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.services.security import (
    check_patient_access,
    enforce_rate_limit,
    get_current_user,
    log_audit,
    require_clinician,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/labs", tags=["Laboratory Intelligence"])

ROOT_DIR = Path(__file__).resolve().parents[3]
RUNTIME_DIR = ROOT_DIR / "backend" / "runtime_data"
UPLOAD_DIR = RUNTIME_DIR / "uploads"
DB_PATH = RUNTIME_DIR / "subrosa.db"

ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp", "application/pdf"}
MAX_BYTES = 20 * 1024 * 1024  # 20 MB


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _resolve_patient_id(user: Dict, requested_patient_id: Optional[str], conn: sqlite3.Connection) -> str:
    if requested_patient_id:
        return requested_patient_id
    row = conn.execute(
        "SELECT patient_id FROM patient_profiles WHERE user_id = ?",
        (user["sub"],),
    ).fetchone()
    if row:
        return row["patient_id"]
    raise HTTPException(status_code=404, detail="Patient profile not found for current user.")


def _resolve_patient_id_for_resource(
    user: Dict,
    requested_patient_id: Optional[str],
    conn: sqlite3.Connection,
    table: str,
    resource_id: str,
) -> str:
    """Resolve patient_id from explicit param, user profile, or resource row (for clinicians)."""
    if requested_patient_id:
        return requested_patient_id
    row = conn.execute(
        "SELECT patient_id FROM patient_profiles WHERE user_id = ?",
        (user["sub"],),
    ).fetchone()
    if row:
        return row["patient_id"]
    if user.get("role") in ("clinician", "admin"):
        res_row = conn.execute(
            f"SELECT patient_id FROM {table} WHERE id = ?",
            (resource_id,),
        ).fetchone()
        if res_row:
            return res_row["patient_id"]
    raise HTTPException(status_code=404, detail="Resource or patient profile not found.")


# ── Request / Response models ───────────────────────────────────────────────

class ResultCorrectionRequest(BaseModel):
    field_name: str = Field(..., description="Field to correct (e.g. 'original_unit', 'clinician_note')")
    new_value: str
    reason: Optional[str] = ""


class VerifyResultRequest(BaseModel):
    confirmed_value: Optional[str] = None
    confirmed_unit: Optional[str] = None
    clinician_note: Optional[str] = ""


class ApproveScanRequest(BaseModel):
    confirm_uncertain: bool = False
    clinician_note: Optional[str] = ""


# ── Utilities ────────────────────────────────────────────────────────────────

def _safe_json(raw: Any) -> Any:
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return raw
    return raw


def _row_to_result_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["validation_notes"] = _safe_json(d.get("validation_notes_json", "[]"))
    d["review_reasons"] = _safe_json(d.get("review_reasons_json", "[]"))
    d["is_abnormal"] = bool(d.get("is_abnormal", 0))
    d["low_confidence"] = bool(d.get("low_confidence", 0))
    d["review_needed"] = bool(d.get("review_needed", 0))
    return d


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post("/scan", summary="Upload and process a laboratory report")
async def scan_lab_report(
    request: Request,
    file: UploadFile = File(...),
    document_id: Optional[str] = Query(default=None),
    patient_id: Optional[str] = Query(default=None),
    user: Dict = Depends(get_current_user),
):
    """
    Upload a laboratory report (JPG/PNG/WEBP/PDF, max 20 MB).
    Processes through OCR → extraction → validation → database storage.
    Returns structured extracted parameters with confidence and review flags.
    """
    enforce_rate_limit(request, limit=20, window_seconds=60)

    conn = _get_db()
    try:
        target_patient_id = _resolve_patient_id(user, patient_id, conn)
    finally:
        conn.close()

    check_patient_access(user, target_patient_id, mode="upload")

    # Validate MIME
    content_type = file.content_type or ""
    if content_type not in ALLOWED_MIME:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type '{content_type}'. Allowed: JPEG, PNG, WEBP, PDF.",
        )

    # Read and size-check file
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds 20 MB limit.",
        )

    # Save to upload directory
    patient_dir = UPLOAD_DIR / target_patient_id / "lab_reports"
    patient_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "report").suffix or ".bin"
    save_path = patient_dir / f"{uuid.uuid4().hex}{suffix}"
    save_path.write_bytes(data)

    log_audit(user["sub"], user.get("role", "patient"), "lab_report_upload", "lab_report_scans", str(save_path), patient_id=target_patient_id)

    # Run pipeline
    from app.services.lab_report_scanner.lab_pipeline import run_lab_pipeline
    result = await run_lab_pipeline(
        file_path=str(save_path),
        mime_type=content_type,
        patient_id=target_patient_id,
        actor_user_id=user["sub"],
        document_id=document_id,
    )

    return JSONResponse(content=result, status_code=status.HTTP_201_CREATED)


@router.get("/scans", summary="List lab report scans for a patient")
async def list_lab_scans(
    request: Request,
    patient_id: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: Dict = Depends(get_current_user),
):
    """List all lab report scans for the authenticated patient, newest first."""
    enforce_rate_limit(request, limit=60, window_seconds=60)

    conn = _get_db()
    try:
        target_patient_id = _resolve_patient_id(user, patient_id, conn)
        check_patient_access(user, target_patient_id, mode="read")

        rows = conn.execute(
            """SELECT id, patient_id, document_id, results_count, pages_processed,
                      overall_confidence, verification_status, created_at, updated_at
               FROM lab_report_scans
               WHERE patient_id = ?
               ORDER BY created_at DESC
               LIMIT ? OFFSET ?""",
            (target_patient_id, limit, offset),
        ).fetchall()

        total = conn.execute(
            "SELECT COUNT(*) FROM lab_report_scans WHERE patient_id = ?",
            (target_patient_id,),
        ).fetchone()[0]
    finally:
        conn.close()

    return {
        "patient_id": target_patient_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "scans": [dict(r) for r in rows],
    }


@router.get("/scans/{scan_id}", summary="Get lab scan details with results")
async def get_lab_scan(
    scan_id: str,
    request: Request,
    patient_id: Optional[str] = Query(default=None),
    user: Dict = Depends(get_current_user),
):
    """Retrieve a specific lab scan and all its extracted results."""
    enforce_rate_limit(request, limit=60, window_seconds=60)

    conn = _get_db()
    try:
        target_patient_id = _resolve_patient_id_for_resource(user, patient_id, conn, "lab_report_scans", scan_id)
        check_patient_access(user, target_patient_id, mode="read")

        scan = conn.execute(
            "SELECT * FROM lab_report_scans WHERE id = ? AND patient_id = ?",
            (scan_id, target_patient_id),
        ).fetchone()
        if not scan:
            raise HTTPException(status_code=404, detail="Lab scan not found.")

        results = conn.execute(
            """SELECT * FROM lab_results
               WHERE scan_id = ?
               ORDER BY source_line_id ASC""",
            (scan_id,),
        ).fetchall()
    finally:
        conn.close()

    scan_dict = dict(scan)
    scan_dict["results"] = [_row_to_result_dict(r) for r in results]
    return scan_dict


@router.get("/results", summary="List lab results for a patient")
async def list_lab_results(
    request: Request,
    patient_id: Optional[str] = Query(default=None),
    test_name: Optional[str] = Query(default=None, description="Filter by normalized test name"),
    review_needed: Optional[bool] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: Dict = Depends(get_current_user),
):
    """List validated lab results, optionally filtered by test name or review status."""
    enforce_rate_limit(request, limit=60, window_seconds=60)

    conn = _get_db()
    try:
        target_patient_id = _resolve_patient_id(user, patient_id, conn)
        check_patient_access(user, target_patient_id, mode="read")

        clauses = ["patient_id = ?", "validation_status != 'invalid'"]
        params: list[Any] = [target_patient_id]

        if test_name:
            clauses.append("normalized_test_name = ?")
            params.append(test_name)
        if review_needed is not None:
            clauses.append("review_needed = ?")
            params.append(1 if review_needed else 0)

        where = " AND ".join(clauses)

        rows = conn.execute(
            f"""SELECT * FROM lab_results
                WHERE {where}
                ORDER BY collection_date DESC, created_at DESC
                LIMIT ? OFFSET ?""",
            params + [limit, offset],
        ).fetchall()

        total = conn.execute(
            f"SELECT COUNT(*) FROM lab_results WHERE {where}",
            params,
        ).fetchone()[0]
    finally:
        conn.close()

    return {
        "patient_id": target_patient_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "results": [_row_to_result_dict(r) for r in rows],
    }


@router.get("/results/history/{test_name}", summary="Lab result trend for a specific test")
async def get_test_history(
    test_name: str,
    request: Request,
    patient_id: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    user: Dict = Depends(get_current_user),
):
    """
    Return chronological history of a specific test parameter for a patient.
    Useful for trending Hemoglobin, HbA1c, Creatinine, etc. over time.
    """
    enforce_rate_limit(request, limit=60, window_seconds=60)

    conn = _get_db()
    try:
        target_patient_id = _resolve_patient_id(user, patient_id, conn)
        check_patient_access(user, target_patient_id, mode="read")

        rows = conn.execute(
            """SELECT id, normalized_test_name, original_value, comparator,
                      numeric_value, original_unit, reference_low, reference_high,
                      abnormality_status, is_abnormal, collection_date, ocr_confidence,
                      validation_status, review_needed, created_at
               FROM lab_results
               WHERE patient_id = ?
                 AND normalized_test_name = ?
                 AND validation_status != 'invalid'
               ORDER BY collection_date ASC, created_at ASC
               LIMIT ?""",
            (target_patient_id, test_name, limit),
        ).fetchall()
    finally:
        conn.close()

    history = []
    for r in rows:
        d = dict(r)
        d["is_abnormal"] = bool(d.get("is_abnormal", 0))
        d["review_needed"] = bool(d.get("review_needed", 0))
        history.append(d)

    return {
        "patient_id": target_patient_id,
        "test_name": test_name,
        "count": len(history),
        "history": history,
    }


@router.get("/results/{result_id}", summary="Get single lab result")
async def get_lab_result(
    result_id: str,
    request: Request,
    patient_id: Optional[str] = Query(default=None),
    user: Dict = Depends(get_current_user),
):
    """Retrieve a single lab result by ID."""
    enforce_rate_limit(request, limit=60, window_seconds=60)

    conn = _get_db()
    try:
        target_patient_id = _resolve_patient_id_for_resource(user, patient_id, conn, "lab_results", result_id)
        check_patient_access(user, target_patient_id, mode="read")

        row = conn.execute(
            "SELECT * FROM lab_results WHERE id = ? AND patient_id = ?",
            (result_id, target_patient_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Lab result not found.")
    finally:
        conn.close()

    return _row_to_result_dict(row)


@router.patch("/results/{result_id}", summary="Add clinician note or correct a result field")
async def correct_lab_result(
    result_id: str,
    body: ResultCorrectionRequest,
    request: Request,
    patient_id: Optional[str] = Query(default=None),
    user: Dict = Depends(get_current_user),
):
    """
    Clinician correction of a lab result field.
    Allowed fields: clinician_note, original_unit, collection_date.
    Original OCR text and original_value are immutable.
    """
    enforce_rate_limit(request, limit=30, window_seconds=60)
    require_clinician(user)

    MUTABLE_FIELDS = {"clinician_note", "original_unit", "collection_date"}
    if body.field_name not in MUTABLE_FIELDS:
        raise HTTPException(
            status_code=400,
            detail=f"Field '{body.field_name}' cannot be modified. Allowed: {sorted(MUTABLE_FIELDS)}",
        )

    conn = _get_db()
    try:
        target_patient_id = _resolve_patient_id_for_resource(user, patient_id, conn, "lab_results", result_id)
        check_patient_access(user, target_patient_id, mode="write")

        row = conn.execute(
            "SELECT * FROM lab_results WHERE id = ? AND patient_id = ?",
            (result_id, target_patient_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Lab result not found.")

        old_value = row[body.field_name] if body.field_name in dict(row) else ""
        ts = now_iso()

        conn.execute(
            f"UPDATE lab_results SET {body.field_name} = ?, updated_at = ? WHERE id = ?",
            (body.new_value, ts, result_id),
        )

        # Audit entry
        conn.execute(
            """INSERT INTO lab_result_audits
               (id, scan_id, result_id, actor_user_id, actor_role,
                action, field_name, old_value, new_value, reason, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                uuid.uuid4().hex,
                row["scan_id"],
                result_id,
                user["sub"],
                user.get("role", "clinician"),
                "field_correction",
                body.field_name,
                str(old_value),
                body.new_value,
                body.reason or "",
                ts,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    log_audit(user["sub"], user.get("role", "clinician"), "lab_result_corrected", "lab_results", result_id, patient_id=target_patient_id)
    return {"result_id": result_id, "field_name": body.field_name, "updated": True}


@router.post("/results/{result_id}/verify", summary="Clinician verification of a lab result")
async def verify_lab_result(
    result_id: str,
    body: VerifyResultRequest,
    request: Request,
    patient_id: Optional[str] = Query(default=None),
    user: Dict = Depends(get_current_user),
):
    """
    Mark a lab result as clinician-verified.
    Optionally confirm corrected value or unit and add a clinical note.
    """
    enforce_rate_limit(request, limit=30, window_seconds=60)
    require_clinician(user)

    conn = _get_db()
    try:
        target_patient_id = _resolve_patient_id_for_resource(user, patient_id, conn, "lab_results", result_id)
        check_patient_access(user, target_patient_id, mode="write")

        row = conn.execute(
            "SELECT * FROM lab_results WHERE id = ? AND patient_id = ?",
            (result_id, target_patient_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Lab result not found.")

        ts = now_iso()
        updates: dict[str, Any] = {
            "review_needed": 0,
            "verified_by_user_id": user["sub"],
            "verified_at": ts,
            "updated_at": ts,
        }
        if body.confirmed_value is not None:
            updates["original_value"] = body.confirmed_value
        if body.confirmed_unit is not None:
            updates["original_unit"] = body.confirmed_unit
        if body.clinician_note:
            updates["clinician_note"] = body.clinician_note

        set_clause = ", ".join(f"{k} = ?" for k in updates)
        conn.execute(
            f"UPDATE lab_results SET {set_clause} WHERE id = ?",
            list(updates.values()) + [result_id],
        )

        conn.execute(
            """INSERT INTO lab_result_audits
               (id, scan_id, result_id, actor_user_id, actor_role,
                action, field_name, old_value, new_value, reason, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                uuid.uuid4().hex,
                row["scan_id"],
                result_id,
                user["sub"],
                user.get("role", "clinician"),
                "clinician_verified",
                "review_needed",
                "1",
                "0",
                body.clinician_note or "",
                ts,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    log_audit(user["sub"], user.get("role", "clinician"), "lab_result_verified", "lab_results", result_id, patient_id=target_patient_id)
    return {"result_id": result_id, "verified": True, "verified_at": ts}


@router.post("/scans/{scan_id}/approve", summary="Approve entire lab scan (clinician)")
async def approve_lab_scan(
    scan_id: str,
    body: ApproveScanRequest,
    request: Request,
    patient_id: Optional[str] = Query(default=None),
    user: Dict = Depends(get_current_user),
):
    """
    Approve all results in a lab scan as clinician-reviewed.
    If confirm_uncertain=False, scans with uncertain results will not be approved.
    """
    enforce_rate_limit(request, limit=20, window_seconds=60)
    require_clinician(user)

    conn = _get_db()
    try:
        target_patient_id = _resolve_patient_id_for_resource(user, patient_id, conn, "lab_report_scans", scan_id)
        check_patient_access(user, target_patient_id, mode="write")

        scan = conn.execute(
            "SELECT * FROM lab_report_scans WHERE id = ? AND patient_id = ?",
            (scan_id, target_patient_id),
        ).fetchone()
        if not scan:
            raise HTTPException(status_code=404, detail="Lab scan not found.")

        # Check for uncertain results
        if not body.confirm_uncertain:
            uncertain_count = conn.execute(
                "SELECT COUNT(*) FROM lab_results WHERE scan_id = ? AND validation_status = 'uncertain'",
                (scan_id,),
            ).fetchone()[0]
            if uncertain_count > 0:
                raise HTTPException(
                    status_code=409,
                    detail=f"{uncertain_count} uncertain result(s) require review. "
                           f"Set confirm_uncertain=true to approve anyway.",
                )

        ts = now_iso()
        conn.execute(
            """UPDATE lab_report_scans
               SET verification_status = 'clinician_verified',
                   verified_by_user_id = ?, verified_at = ?, updated_at = ?
               WHERE id = ?""",
            (user["sub"], ts, ts, scan_id),
        )
        conn.execute(
            """UPDATE lab_results
               SET review_needed = 0, verified_by_user_id = ?,
                   verified_at = ?, updated_at = ?
               WHERE scan_id = ? AND review_needed = 1""",
            (user["sub"], ts, ts, scan_id),
        )

        if body.clinician_note:
            # Update note on all results in scan
            conn.execute(
                "UPDATE lab_results SET clinician_note = ? WHERE scan_id = ?",
                (body.clinician_note, scan_id),
            )

        conn.execute(
            """INSERT INTO lab_result_audits
               (id, scan_id, result_id, actor_user_id, actor_role,
                action, field_name, old_value, new_value, reason, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                uuid.uuid4().hex, scan_id, None, user["sub"],
                user.get("role", "clinician"),
                "scan_approved", "verification_status",
                "pending_review", "clinician_verified",
                body.clinician_note or "", ts,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    log_audit(user["sub"], user.get("role", "clinician"), "lab_scan_approved", "lab_report_scans", scan_id, patient_id=target_patient_id)
    return {"scan_id": scan_id, "approved": True, "verified_at": ts}
