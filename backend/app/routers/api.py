import json
import re
import secrets
from pathlib import Path
from typing import Dict

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import StreamingResponse

from app.ai import AIProviderError, ai_manager
from app.ai.prompts import get_instruction_modules, instruction_assembler, personality_store
from app.ai.prompts.config_store import PersonalityUpdateRequest
from app.config import settings
from app.contracts.automation import AutomationEvent, StubAutomationDispatcher
from app.contracts.rag import StubMedicalKnowledgeRetriever
from app.db.sqlite_db import UPLOAD_DIR, now_iso, sqlite_db
from app.models.schemas import (
    AssistantQuery,
    FollowUpCreate,
    LoginRequest,
    ObservationDecision,
    PatientProfileUpdate,
    PrescriptionCreate,
    PrescriptionUpdate,
    RegisterRequest,
    RppgLogCreate,
    SymptomEntryCreate,
)
from app.services.assistant_adapter import assistant_adapter
from app.services.document_processor import process_document_bytes, validate_upload
from app.services.memory import append_message, create_conversation, get_conversation_messages, list_memories
from app.services.pdf_report import generate_patient_summary_pdf
from app.services.rag import rag_service
from app.services.security import (
    check_patient_access,
    create_session_record,
    enforce_rate_limit,
    get_current_user,
    hash_password,
    log_activity,
    log_audit,
    require_admin,
    require_clinician,
    sanitize_text,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["sub-rosa"])
rag_stub = StubMedicalKnowledgeRetriever()
automation_stub = StubAutomationDispatcher()
DEFAULT_PATIENT_ID = "PT-SR-0042"


def _load_workspace_payload(patient_id: str, role: str) -> dict:
    with sqlite_db.connect() as conn:
        p = conn.execute("SELECT * FROM patient_profiles WHERE patient_id=?", (patient_id,)).fetchone()
        cnt = conn.execute("SELECT * FROM patient_contacts WHERE patient_id=?", (patient_id,)).fetchone()
        ec = conn.execute("SELECT * FROM emergency_contacts WHERE patient_id=? AND archived=0 ORDER BY priority_order ASC LIMIT 1", (patient_id,)).fetchone()
        alg_rows = conn.execute("SELECT allergen FROM allergies WHERE patient_id=? AND status='Active'", (patient_id,)).fetchall()
        cnd_rows = conn.execute("SELECT condition_name FROM conditions WHERE patient_id=? AND clinical_status IN ('Active','Chronic')", (patient_id,)).fetchall()

        docs = []
        doc_rows = conn.execute(
            """
            SELECT d.*, e.ocr_engine, e.extracted_text, e.summary, e.missing_info_note, e.extracted_fields_json
            FROM medical_documents d
            LEFT JOIN document_extractions e ON e.document_id = d.id
            WHERE d.patient_id = ? AND d.processing_status != 'archived'
            ORDER BY d.uploaded_at DESC
            """,
            (patient_id,),
        ).fetchall()
        for r in doc_rows:
            try:
                fields = json.loads(r["extracted_fields_json"] or "[]")
            except Exception:
                fields = []
            docs.append(
                {
                    "id": r["id"],
                    "name": r["file_name"],
                    "category": r["category"],
                    "sizeBytes": r["size_bytes"],
                    "uploadedAt": r["uploaded_at"],
                    "status": r["processing_status"],
                    "provenance": r["provenance"],
                    "ocr_engine": r["ocr_engine"],
                    "extracted_text": r["extracted_text"] or "",
                    "summary": r["summary"] or "",
                    "missingNote": r["missing_info_note"] or "",
                    "extractedFields": fields,
                    "storedPath": r["storage_object_path"],
                }
            )

        symptoms = [
            {
                "id": r["id"],
                "date": r["recorded_date"],
                "title": r["title"],
                "duration": r["duration"],
                "severity": r["severity"],
                "notes": r["notes"],
                "provenance": r["provenance"],
            }
            for r in conn.execute("SELECT * FROM symptoms_entries WHERE patient_id=? ORDER BY recorded_date DESC", (patient_id,)).fetchall()
        ]

        prescriptions = [
            {
                "id": r["id"],
                "medication": r["medication"],
                "dosage": r["dosage"],
                "frequency": r["frequency"],
                "duration": r["duration"],
                "schedule": {
                    "morning": bool(r["morning"]),
                    "afternoon": bool(r["afternoon"]),
                    "night": bool(r["night"]),
                    "prn": bool(r["prn"]),
                },
                "instruction": r["instruction"],
                "verified": bool(r["verified_by_clinician"]),
                "provenance": r["provenance"],
            }
            for r in conn.execute("SELECT * FROM prescriptions WHERE patient_id=? ORDER BY updated_at DESC", (patient_id,)).fetchall()
        ]

        observations = [
            {
                "id": r["id"],
                "title": r["title"],
                "severity": r["severity"],
                "provenance": r["provenance"],
                "status": r["status"],
                "clinicianNote": r["clinician_note"],
                "summary": r["summary"],
                "uncertainty": r["uncertainty"],
                "referenceTitle": r["reference_title"],
                "referenceExcerpt": r["reference_excerpt"],
                "sourceDocId": r["source_doc_id"],
            }
            for r in conn.execute("SELECT * FROM risk_observations WHERE patient_id=?", (patient_id,)).fetchall()
        ]

        followups = [
            {
                "id": r["id"],
                "type": r["item_type"],
                "text": r["text"],
                "due_date": r["due_date"],
                "provenance": r["provenance"],
                "approvedByClinician": bool(r["approved_by_clinician"]),
                "completed": bool(r["completed"]),
            }
            for r in conn.execute("SELECT * FROM follow_ups WHERE patient_id=?", (patient_id,)).fetchall()
        ]

        rppg = []
        for r in conn.execute("SELECT * FROM vital_measurements WHERE patient_id=? AND pulse_bpm IS NOT NULL ORDER BY measured_at DESC", (patient_id,)).fetchall():
            notes_txt = r["notes"] or ""
            ref_match = re.search(r"Reference device BPM:\s*(\d+)", notes_txt)
            rppg.append(
                {
                    "id": r["id"],
                    "timestamp": r["measured_at"][:16].replace("T", " "),
                    "bpm": r["pulse_bpm"],
                    "sqi": r["signal_quality"] or r["confidence_level"],
                    "mode": "Validated Device" if r["device_source"] == "validated_device" else (r["confidence_level"] or "Contactless rPPG Estimate"),
                    "device_source": r["device_source"],
                    "referenceBpm": int(ref_match.group(1)) if ref_match else None,
                }
            )

        notifs = [
            {
                "id": r["id"],
                "title": r["title"],
                "body": r["body"],
                "time": r["created_at"][:10],
                "category": r["category"],
                "read": bool(r["read"]),
                "targetRoute": r["target_route"],
            }
            for r in conn.execute("SELECT * FROM notifications WHERE patient_id=? ORDER BY created_at DESC", (patient_id,)).fetchall()
        ]

        reviews = []
        if role in ("clinician", "admin"):
            reviews = [
                {
                    "id": r["id"],
                    "timestamp": r["created_at"][:16].replace("T", " "),
                    "actor": r["actor_name"],
                    "action": r["summary"],
                    "provenance": r["provenance"],
                }
                for r in conn.execute(
                    "SELECT * FROM activity_events WHERE patient_id=? AND actor_role='clinician' ORDER BY created_at DESC",
                    (patient_id,),
                ).fetchall()
            ]

    patient_summary = {
        "id": p["patient_id"] if p else patient_id,
        "fullName": p["full_name"] if p else "Demo Patient",
        "age": p["age"] if p else 44,
        "sex": p["sex_at_birth"] if p else "Male",
        "bloodGroup": p["blood_group"] if p else "",
        "phone": cnt["primary_phone"] if cnt else "",
        "email": cnt["email"] if cnt else "",
        "preferredLanguage": p["primary_language"] if p else "English",
        "emergencyContact": f"{ec['contact_name']} ({ec['relationship']}) — {ec['primary_phone']}" if ec else "",
        "allergies": ", ".join(r["allergen"] for r in alg_rows) or "None recorded",
        "chronicConditions": ", ".join(r["condition_name"] for r in cnd_rows) or "None recorded",
        "lastUpdated": (p["updated_at"][:10] if p else ""),
    }

    return {
        "role": role,
        "patient": patient_summary,
        "documents": docs,
        "symptomsAndHistory": symptoms,
        "prescriptions": prescriptions,
        "riskObservations": observations,
        "suggestedFollowUps": followups,
        "rppgMeasurements": rppg,
        "notifications": notifs,
        "reviewHistory": reviews,
        "ragBoundary": {"status": "qdrant_local_ready", "xai_voice_configured": bool(settings.xai_api_key)},
    }


@router.get("/health")
def health_check() -> dict:
    local_ai = ai_manager.health_status()
    return {
        "status": "ok",
        "service": "sub-rosa-api",
        "database": "sqlite_relational",
        "rag_status": "qdrant_local_ready",
        "grok_voice_configured": bool(settings.cloud_ai_enabled and settings.xai_api_key),
        "automation_status": "stub_only",
        "local_ai": local_ai,
    }


@router.get("/ai/status")
def get_local_ai_status(user: Dict[str, str] = Depends(get_current_user)) -> dict:
    """Safe localhost AI status & telemetry view (never exposes Ollama admin endpoints)."""
    return {
        "user_role": user.get("role", ""),
        **ai_manager.health_status(),
    }


@router.post("/ai/cancel/{request_id}")
def cancel_ai_generation(request_id: str, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    cancelled = ai_manager.cancel_request(request_id)
    log_audit(user["sub"], user["role"], "cancel_ai_generation", "ai_request", request_id, None, "allowed" if cancelled else "not_found")
    return {"request_id": request_id, "cancelled": cancelled}


@router.get("/ai/personality")
def get_ai_personality(user: Dict[str, str] = Depends(get_current_user)) -> dict:
    cfg = personality_store.load()
    modules = [
        {
            "id": m.id,
            "order": m.order,
            "title": m.title,
            "purpose": m.purpose,
            "protected": m.protected,
        }
        for m in get_instruction_modules()
    ]
    return {
        "config": cfg.model_dump(),
        "modules": modules,
        "can_edit": user.get("role") == "admin",
        "protected_note": "Medical safety, RAG untrusted-data rules, privacy, and emergency instructions cannot be disabled.",
    }


@router.put("/ai/personality")
def update_ai_personality(payload: PersonalityUpdateRequest, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    require_admin(user)
    updated = personality_store.update(payload, actor_email=user.get("email", user["sub"]))
    log_audit(user["sub"], user["role"], "update_ai_personality", "ai_personality_config", "aditya", None, "allowed")
    return {"config": updated.model_dump()}


@router.get("/ai/instructions/preview")
def preview_ai_instructions(language: str = "en", voice_mode: bool = False, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    require_admin(user)
    assembled = instruction_assembler.assemble(language=language, voice_mode=voice_mode)
    return {
        "module_order": assembled.module_order,
        "protected_modules": assembled.protected_modules,
        "active_language": assembled.active_language,
        "system_prompt": assembled.system_prompt,
        "char_count": len(assembled.system_prompt),
    }


@router.post("/auth/register")
def register_user(req: RegisterRequest, request: Request) -> dict:
    enforce_rate_limit(request, limit=30, window_seconds=60)
    if not req.consent_acknowledged:
        raise HTTPException(status_code=400, detail="Prototype non-diagnostic notice must be acknowledged.")
    email = sanitize_text(req.email, 160).lower()
    full_name = sanitize_text(req.full_name, 120)
    ts = now_iso()

    with sqlite_db.connect() as conn:
        exists = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="Email is already registered in this workspace.")
        user_id = f"USR-{secrets.token_hex(5)}"
        conn.execute(
            "INSERT INTO users VALUES (?,?,?,?,?,0,'none','active',?,?)",
            (user_id, email, hash_password(req.password), req.role, full_name, ts, ts),
        )
        conn.execute(
            "INSERT INTO user_preferences VALUES (?,?,?,?,?,?,?,?,?,?)",
            (user_id, "en", "in_app", 0, 0, "standard", 1, 1, 1, ts),
        )
        if req.role == "patient":
            pt_id = f"PT-{secrets.token_hex(4).upper()}"
            conn.execute(
                "INSERT INTO patient_profiles VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pt_id, user_id, full_name, full_name.split()[0], "", None, "Male", "", "", "", "Indian", "English", "active", "unverified", ts, ts),
            )
            conn.execute(
                "INSERT INTO patient_contacts VALUES (?,?,?,?,?,?,?)",
                (f"cnt-{secrets.token_hex(4)}", pt_id, "+91-00000-00000", "", email, "In-App", ts),
            )
            conn.execute(
                "INSERT INTO medical_histories VALUES (?,?,?,?,?,?,?,?,?,?)",
                (f"mh-{secrets.token_hex(4)}", pt_id, "", "Standard medical care", "Not specified", "Independent", "", "patient_provided", 0, ts),
            )
            conn.execute(
                "INSERT INTO lifestyle_records VALUES (?,?,?,?,?,?,?,?,?,?)",
                (f"life-{secrets.token_hex(4)}", pt_id, "Never", "None", "Moderate", "Balanced", 7.0, "", "", ts),
            )
            conn.execute(
                "INSERT INTO consent_records VALUES (?,?,?,?,?,?,?,?)",
                (f"con-{secrets.token_hex(4)}", pt_id, "India DPDP Act 2023 Explicit Consent", "Core healthcare profile storage.", 1, "India DPDP Act 2023", "", ts),
            )
        elif req.role == "clinician":
            conn.execute(
                "INSERT INTO clinician_profiles VALUES (?,?,?,?,?,?,?)",
                (f"CLN-{secrets.token_hex(4).upper()}", user_id, full_name, "General Medicine", "", "Partner Clinic", email),
            )

    sess = create_session_record(user_id, req.role, email, "Registration Web Session")
    log_audit(user_id, req.role, "register", "users", user_id, None, "allowed")
    return {
        "access_token": sess["token"],
        "user": {"id": user_id, "full_name": full_name, "email": email, "role": req.role},
    }


@router.post("/auth/login")
def login_user(req: LoginRequest, request: Request) -> dict:
    enforce_rate_limit(request, limit=30, window_seconds=60)
    email = sanitize_text(req.email, 160).lower()
    with sqlite_db.connect() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if not user or not verify_password(req.password, user["password_hash"]):
        log_audit(email, "anonymous", "login_failed", "users", email, None, "denied")
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if req.role and user["role"] != req.role:
        raise HTTPException(status_code=403, detail=f"Account is not registered for role '{req.role}'.")

    sess = create_session_record(user["id"], user["role"], email, "Web Browser Login")
    log_audit(user["id"], user["role"], "login", "users", user["id"], None, "allowed")
    return {
        "access_token": sess["token"],
        "user": {"id": user["id"], "full_name": user["full_name"], "email": email, "role": user["role"]},
    }


@router.get("/workspace")
def get_workspace(patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="read")
    return _load_workspace_payload(patient_id, user["role"])


@router.put("/patient/profile")
def update_profile(payload: PatientProfileUpdate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    ts = now_iso()
    with sqlite_db.connect() as conn:
        conn.execute(
            "UPDATE patient_profiles SET full_name=?, age=?, sex_at_birth=?, blood_group=?, primary_language=?, updated_at=? WHERE patient_id=?",
            (sanitize_text(payload.fullName, 120), payload.age, payload.sex, sanitize_text(payload.bloodGroup, 12), sanitize_text(payload.preferredLanguage, 32), ts, patient_id),
        )
        conn.execute(
            "UPDATE patient_contacts SET primary_phone=?, updated_at=? WHERE patient_id=?",
            (sanitize_text(payload.phone, 32), ts, patient_id),
        )
    log_activity(patient_id, user["email"], user["role"], "Patient Profile", "Updated quick profile fields.")
    return {"patient": _load_workspace_payload(patient_id, user["role"])["patient"]}


@router.post("/symptoms")
def add_symptom(payload: SymptomEntryCreate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    sym_id = f"sym-{secrets.token_hex(5)}"
    today = now_iso()[:10]
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO symptoms_entries VALUES (?,?,?,?,?,?,?,?,?)",
            (sym_id, patient_id, today, sanitize_text(payload.title, 200), sanitize_text(payload.duration, 80), sanitize_text(payload.severity, 60), sanitize_text(payload.notes, 1000), "patient_provided", "Active"),
        )
    log_activity(patient_id, user["email"], user["role"], "Symptoms & History", f"Added symptom: {payload.title}.")
    return {"entry": {"id": sym_id, "date": today, **payload.model_dump(), "provenance": "patient_provided"}}


@router.post("/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    category: str = Form(default="Lab Report"),
    patient_id: str = Form(default=DEFAULT_PATIENT_ID),
    user: Dict[str, str] = Depends(get_current_user),
) -> dict:
    check_patient_access(user, patient_id, mode="upload")
    data = await file.read()
    valid, reason = validate_upload(file.filename or "", file.content_type or "", data)
    if not valid:
        raise HTTPException(status_code=400, detail=reason)

    doc_id = f"doc-{secrets.token_hex(5)}"
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(file.filename or "upload.bin").name)[:100]
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest = UPLOAD_DIR / f"{doc_id}_{safe_name}"
    dest.write_bytes(data)

    processed = process_document_bytes(file.filename or "upload.bin", file.content_type or "", data)
    ts = now_iso()

    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO medical_documents VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (doc_id, patient_id, file.filename, sanitize_text(category, 60), str(dest), file.content_type or "application/octet-stream", len(data), processed["status"], 1, "extracted", ts[:10]),
        )
        conn.execute(
            "INSERT INTO document_extractions VALUES (?,?,?,?,?,?,?,?,?,?)",
            (f"ext-{secrets.token_hex(5)}", doc_id, patient_id, processed["ocr_engine"], processed["extracted_text"], processed["summary"], processed["missingNote"], json.dumps(processed["extractedFields"]), 0, ts),
        )

    if processed.get("extracted_text"):
        rag_service.index_document(patient_id, doc_id, file.filename or safe_name, str(processed["extracted_text"]))

    automation_stub.emit(
        AutomationEvent(
            event_type="document.uploaded",
            actor_id=user["sub"],
            patient_id=patient_id,
            consent_verified=True,
            clinician_approved=False,
            payload={"doc_id": doc_id},
        )
    )
    log_activity(patient_id, user["email"], user["role"], "Medical Documents", f"Uploaded {file.filename} ({category}).", "extracted")
    return {
        "document": {
            "id": doc_id,
            "name": file.filename,
            "category": category,
            "sizeBytes": len(data),
            "uploadedAt": ts[:10],
            "provenance": "extracted",
            "storedPath": str(dest),
            **processed,
        }
    }


@router.post("/documents/{doc_id}/retry")
def retry_document(doc_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="upload")
    with sqlite_db.connect() as conn:
        doc = conn.execute("SELECT * FROM medical_documents WHERE id=? AND patient_id=?", (doc_id, patient_id)).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        raw_path = doc["storage_object_path"]
        if raw_path and Path(raw_path).exists():
            processed = process_document_bytes(doc["file_name"], doc["mime_type"] or "", Path(raw_path).read_bytes())
        else:
            processed = {"status": "processed", "ocr_engine": "manual-ready", "extracted_text": "", "summary": "Marked ready for manual clinician visual verification.", "missingNote": "Verify physical document.", "extractedFields": []}
        conn.execute("UPDATE medical_documents SET processing_status=? WHERE id=?", (processed["status"], doc_id))
        conn.execute("UPDATE document_extractions SET ocr_engine=?, extracted_text=?, summary=?, missing_info_note=? WHERE document_id=?", (processed["ocr_engine"], processed["extracted_text"], processed["summary"], processed["missingNote"], doc_id))
    return {"document": {"id": doc_id, "name": doc["file_name"], **processed}}


@router.get("/documents/{doc_id}/file")
def download_original_document(doc_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> Response:
    check_patient_access(user, patient_id, mode="read")
    with sqlite_db.connect() as conn:
        doc = conn.execute("SELECT file_name, mime_type, storage_object_path FROM medical_documents WHERE id=? AND patient_id=?", (doc_id, patient_id)).fetchone()
    if not doc or not doc["storage_object_path"] or not Path(doc["storage_object_path"]).exists():
        raise HTTPException(status_code=404, detail="Original binary unavailable for seeded demo entry.")
    return Response(content=Path(doc["storage_object_path"]).read_bytes(), media_type=doc["mime_type"] or "application/octet-stream")


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        doc = conn.execute("SELECT storage_object_path FROM medical_documents WHERE id=? AND patient_id=?", (doc_id, patient_id)).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        if doc["storage_object_path"] and Path(doc["storage_object_path"]).exists():
            Path(doc["storage_object_path"]).unlink()
        conn.execute("DELETE FROM medical_documents WHERE id=? AND patient_id=?", (doc_id, patient_id))
    rag_service.delete_document_vectors(patient_id, doc_id)
    log_audit(user["sub"], user["role"], "delete_document", "medical_documents", doc_id, patient_id, "allowed")
    return {"deleted": doc_id}


@router.post("/prescriptions")
def create_prescription(payload: PrescriptionCreate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    is_clin = user["role"] == "clinician"
    rx_id = f"rx-{secrets.token_hex(5)}"
    prov = "clinician_confirmed" if is_clin else "patient_provided"
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO prescriptions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (rx_id, patient_id, payload.source_doc_id, sanitize_text(payload.medication, 160), sanitize_text(payload.dosage, 100), sanitize_text(payload.frequency, 100), sanitize_text(payload.duration, 80), int(payload.morning), int(payload.afternoon), int(payload.night), int(payload.prn), sanitize_text(payload.instruction, 400), int(is_clin), prov, now_iso()),
        )
    return {
        "prescription": {
            "id": rx_id,
            "medication": payload.medication,
            "dosage": payload.dosage,
            "frequency": payload.frequency,
            "duration": payload.duration,
            "schedule": {"morning": payload.morning, "afternoon": payload.afternoon, "night": payload.night, "prn": payload.prn},
            "instruction": payload.instruction,
            "verified": is_clin,
            "provenance": prov,
        }
    }


@router.patch("/prescriptions/{rx_id}")
def update_prescription(rx_id: str, payload: PrescriptionUpdate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    updates = payload.model_dump(exclude_none=True)
    if "verified" in updates:
        require_clinician(user)
    with sqlite_db.connect() as conn:
        row = conn.execute("SELECT * FROM prescriptions WHERE id=? AND patient_id=?", (rx_id, patient_id)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Prescription not found.")
        verified = int(updates.get("verified", row["verified_by_clinician"]))
        prov = "clinician_confirmed" if updates.get("verified") is True else ("extracted" if updates.get("verified") is False else row["provenance"])
        conn.execute(
            "UPDATE prescriptions SET medication=?, dosage=?, frequency=?, duration=?, instruction=?, verified_by_clinician=?, provenance=?, updated_at=? WHERE id=?",
            (
                updates.get("medication", row["medication"]),
                updates.get("dosage", row["dosage"]),
                updates.get("frequency", row["frequency"]),
                updates.get("duration", row["duration"]),
                updates.get("instruction", row["instruction"]),
                verified,
                prov,
                now_iso(),
                rx_id,
            ),
        )
        updated = dict(conn.execute("SELECT * FROM prescriptions WHERE id=?", (rx_id,)).fetchone())
    updated["verified"] = bool(updated["verified_by_clinician"])
    return {"prescription": updated}


@router.post("/clinical-review/observations/{obs_id}")
def review_observation(obs_id: str, decision: ObservationDecision, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    require_clinician(user)
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        row = conn.execute("SELECT * FROM risk_observations WHERE id=? AND patient_id=?", (obs_id, patient_id)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Observation not found.")
        prov = "clinician_confirmed" if decision.status == "confirmed" else row["provenance"]
        conn.execute(
            "UPDATE risk_observations SET status=?, clinician_note=?, provenance=? WHERE id=?",
            (decision.status, sanitize_text(decision.clinicianNote, 600), prov, obs_id),
        )
        updated = dict(conn.execute("SELECT * FROM risk_observations WHERE id=?", (obs_id,)).fetchone())
    log_activity(patient_id, user["email"], "clinician", "Early Risk Review", f"Marked observation {obs_id} as {decision.status}.", "clinician_confirmed")
    return {"observation": updated}


@router.post("/clinical-review/follow-ups")
def add_clinician_followup(payload: FollowUpCreate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    require_clinician(user)
    check_patient_access(user, patient_id, mode="write")
    fu_id = f"fu-{secrets.token_hex(5)}"
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO follow_ups VALUES (?,?,?,?,?,?,?,0)",
            (fu_id, patient_id, "Clinician Plan", sanitize_text(payload.text, 300), "", "clinician_confirmed", 1),
        )
    return {"followUp": {"id": fu_id, "type": "Clinician Plan", "text": payload.text.strip(), "provenance": "clinician_confirmed", "approvedByClinician": True}}


@router.get("/reports/summary.pdf")
def export_summary_pdf(patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> Response:
    check_patient_access(user, patient_id, mode="read")
    state = _load_workspace_payload(patient_id, user["role"])
    pdf_bytes = generate_patient_summary_pdf(state)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="SUB_ROSA_Summary_{patient_id}.pdf"'},
    )


@router.post("/assistant/query")
def query_assistant(payload: AssistantQuery, request: Request, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    enforce_rate_limit(request, limit=60, window_seconds=60)
    check_patient_access(user, payload.patient_id, mode="read")
    state = _load_workspace_payload(payload.patient_id, user["role"])
    rag_chunks = rag_service.search_patient_knowledge(payload.patient_id, payload.message, limit=4)
    memories = list_memories(user["sub"], payload.patient_id)

    conv_id = payload.conversation_id
    history = get_conversation_messages(user["sub"], conv_id) if conv_id else []
    if conv_id and history is None:
        raise HTTPException(status_code=404, detail="Conversation not found or unauthorized.")

    result = assistant_adapter.respond(payload.message, payload.language, state, rag_chunks, memories, history=history)

    if not conv_id:
        conv = create_conversation(user["sub"], payload.patient_id, payload.message[:48])
        conv_id = conv["id"]
    resolved_lang = str(result.get("language") or payload.language)
    append_message(user["sub"], conv_id, "user", payload.message, resolved_lang, provenance="patient_provided")
    append_message(
        user["sub"],
        conv_id,
        "assistant",
        str(result["reply"]),
        resolved_lang,
        provenance=str(result["provenance"]),
        citations=list(result.get("citations", [])),
    )
    return {**result, "conversation_id": conv_id}


@router.post("/assistant/stream")
def stream_assistant(payload: AssistantQuery, request: Request, user: Dict[str, str] = Depends(get_current_user)) -> StreamingResponse:
    enforce_rate_limit(request, limit=60, window_seconds=60)
    check_patient_access(user, payload.patient_id, mode="read")
    state = _load_workspace_payload(payload.patient_id, user["role"])
    rag_chunks = rag_service.search_patient_knowledge(payload.patient_id, payload.message, limit=4)
    memories = list_memories(user["sub"], payload.patient_id)

    conv_id = payload.conversation_id
    history = get_conversation_messages(user["sub"], conv_id) if conv_id else []
    if conv_id and history is None:
        raise HTTPException(status_code=404, detail="Conversation not found or unauthorized.")
    if not conv_id:
        conv = create_conversation(user["sub"], payload.patient_id, payload.message[:48])
        conv_id = conv["id"]

    append_message(user["sub"], conv_id, "user", payload.message, payload.language, provenance="patient_provided")
    req_obj, refusal, citations, stream_iter = assistant_adapter.stream_respond(
        payload.message, payload.language, state, rag_chunks, memories, history=history
    )

    def event_stream():
        if refusal is not None:
            append_message(user["sub"], conv_id, "assistant", str(refusal["reply"]), payload.language, provenance=str(refusal["provenance"]), citations=[])
            yield f"data: {json.dumps({'type': 'meta', 'conversation_id': conv_id, 'provider': refusal['provider'], 'citations': []})}\n\n"
            yield f"data: {json.dumps({'type': 'delta', 'delta': refusal['reply']})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'conversation_id': conv_id, 'reply': refusal['reply'], 'fallback_used': False})}\n\n"
            return

        assert req_obj is not None and stream_iter is not None
        yield f"data: {json.dumps({'type': 'meta', 'request_id': req_obj.request_id, 'conversation_id': conv_id, 'model': req_obj.model, 'citations': citations})}\n\n"
        collected: list[str] = []
        try:
            for chunk in stream_iter:
                if chunk.delta:
                    collected.append(chunk.delta)
                    yield f"data: {json.dumps({'type': 'delta', 'request_id': chunk.request_id, 'delta': chunk.delta})}\n\n"
                if chunk.done:
                    full_reply = "".join(collected).strip()
                    prov = "evidence_supported" if citations else "ai_suggested"
                    if full_reply:
                        append_message(user["sub"], conv_id, "assistant", full_reply, payload.language, provenance=prov, citations=citations)
                    yield f"data: {json.dumps({'type': 'done', 'request_id': chunk.request_id, 'conversation_id': conv_id, 'reply': full_reply, 'telemetry': chunk.telemetry, 'citations': citations})}\n\n"
        except AIProviderError as exc:
            yield f"data: {json.dumps({'type': 'error', 'request_id': req_obj.request_id, 'code': exc.code, 'message': exc.user_message})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/rppg/measurements")
def log_rppg_measurement(payload: RppgLogCreate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    vit_id = f"vit-{secrets.token_hex(5)}"
    ts = now_iso()
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO vital_measurements VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (vit_id, patient_id, ts, None, None, None, None, None, payload.bpm, None, None, None, "rppg_estimate", payload.sqi, payload.mode, f"Reference device BPM: {payload.referenceBpm}" if payload.referenceBpm else "Contactless rPPG log"),
        )
    return {"measurement": {"id": vit_id, "timestamp": ts[:16].replace("T", " "), **payload.model_dump()}}


@router.post("/workspace/reset")
def reset_workspace(user: Dict[str, str] = Depends(get_current_user)) -> dict:
    sqlite_db.reset()
    return {"status": "reset", "patient_id": DEFAULT_PATIENT_ID}
