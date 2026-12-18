"""
Master Patient Profile API covering all 20 independent profile sections,
Dynamic Completion Engine, Clinician Verification, Missing-Info Requests,
Caregiver Authorization, Consent, Sessions/2FA, and Permitted Data Export.
"""

import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Request

from app.db.sqlite_db import now_iso, sqlite_db
from app.models.schemas import (
    AllergyIn,
    AppointmentIn,
    CaregiverAuthIn,
    ClinicianAssignmentIn,
    ClinicianVerifyRecord,
    ConditionIn,
    ConsentUpdate,
    ContactAddressUpdate,
    EmergencyContactIn,
    FamilyHistoryIn,
    IdentifierCreate,
    IdentityUpdate,
    ImmunizationIn,
    InsuranceIn,
    LifestyleUpdate,
    MedicalBackgroundUpdate,
    MedicationIn,
    MissingInfoRequest,
    PasswordChangeRequest,
    PreferencesUpdate,
    ProcedureIn,
    TwoFactorToggleRequest,
    VitalIn,
)
from app.services.completion import compute_profile_completion
from app.services.security import (
    check_patient_access,
    enforce_rate_limit,
    get_current_user,
    hash_password,
    log_activity,
    log_audit,
    require_clinician,
    sanitize_text,
    verify_password,
)

router = APIRouter(prefix="/api/profile", tags=["master-patient-profile"])

DEFAULT_PATIENT_ID = "PT-SR-0042"


def _fetch_full_profile(patient_id: str, user: Dict[str, str]) -> dict:
    with sqlite_db.connect() as conn:
        identity = conn.execute("SELECT * FROM patient_profiles WHERE patient_id = ?", (patient_id,)).fetchone()
        if not identity:
            raise HTTPException(status_code=404, detail="Patient profile not found.")
        identifiers = [dict(r) for r in conn.execute("SELECT * FROM patient_identifiers WHERE patient_id = ?", (patient_id,)).fetchall()]
        contact = conn.execute("SELECT * FROM patient_contacts WHERE patient_id = ?", (patient_id,)).fetchone()
        addresses = [dict(r) for r in conn.execute("SELECT * FROM patient_addresses WHERE patient_id = ?", (patient_id,)).fetchall()]
        emergency = [dict(r) for r in conn.execute("SELECT * FROM emergency_contacts WHERE patient_id = ? AND archived = 0 ORDER BY priority_order ASC", (patient_id,)).fetchall()]
        med_bg = conn.execute("SELECT * FROM medical_histories WHERE patient_id = ?", (patient_id,)).fetchone()
        allergies = [dict(r) for r in conn.execute("SELECT * FROM allergies WHERE patient_id = ? AND status != 'Archived' ORDER BY updated_at DESC", (patient_id,)).fetchall()]
        conditions = [dict(r) for r in conn.execute("SELECT * FROM conditions WHERE patient_id = ? AND clinical_status != 'Archived' ORDER BY updated_at DESC", (patient_id,)).fetchall()]
        medications = [dict(r) for r in conn.execute("SELECT * FROM medications WHERE patient_id = ? AND status != 'Archived' ORDER BY updated_at DESC", (patient_id,)).fetchall()]
        prescriptions = [dict(r) for r in conn.execute("SELECT * FROM prescriptions WHERE patient_id = ? ORDER BY updated_at DESC", (patient_id,)).fetchall()]
        procedures = [dict(r) for r in conn.execute("SELECT * FROM procedures WHERE patient_id = ? AND archived = 0 ORDER BY procedure_date DESC", (patient_id,)).fetchall()]
        family = [dict(r) for r in conn.execute("SELECT * FROM family_histories WHERE patient_id = ? AND archived = 0", (patient_id,)).fetchall()]
        lifestyle = conn.execute("SELECT * FROM lifestyle_records WHERE patient_id = ?", (patient_id,)).fetchone()
        vitals = [dict(r) for r in conn.execute("SELECT * FROM vital_measurements WHERE patient_id = ? ORDER BY measured_at DESC", (patient_id,)).fetchall()]
        immunizations = [dict(r) for r in conn.execute("SELECT * FROM immunizations WHERE patient_id = ? AND archived = 0 ORDER BY administered_date DESC", (patient_id,)).fetchall()]
        docs = [
            dict(r)
            for r in conn.execute(
                """
                SELECT d.*, e.ocr_engine, e.extracted_text, e.summary, e.missing_info_note, e.extracted_fields_json, e.verified_by_clinician
                FROM medical_documents d
                LEFT JOIN document_extractions e ON e.document_id = d.id
                WHERE d.patient_id = ? AND d.processing_status != 'archived'
                ORDER BY d.uploaded_at DESC
                """,
                (patient_id,),
            ).fetchall()
        ]
        for d in docs:
            try:
                d["extractedFields"] = json.loads(d.pop("extracted_fields_json", "[]") or "[]")
            except Exception:
                d["extractedFields"] = []
        clinicians = [
            dict(r)
            for r in conn.execute(
                """
                SELECT a.*, c.full_name, c.specialty, c.facility, c.contact_email, c.registration_number
                FROM patient_clinician_assignments a
                JOIN clinician_profiles c ON c.clinician_id = a.clinician_id
                WHERE a.patient_id = ? ORDER BY a.created_at DESC
                """,
                (patient_id,),
            ).fetchall()
        ]
        caregivers = [
            dict(r)
            for r in conn.execute(
                """
                SELECT ca.*, cg.full_name, cg.relationship, cg.phone, cg.email
                FROM caregiver_authorizations ca
                JOIN caregiver_profiles cg ON cg.caregiver_id = ca.caregiver_id
                WHERE ca.patient_id = ? ORDER BY ca.granted_at DESC
                """,
                (patient_id,),
            ).fetchall()
        ]
        insurance = [dict(r) for r in conn.execute("SELECT * FROM insurance_records WHERE patient_id = ? AND archived = 0", (patient_id,)).fetchall()]
        appointments = [dict(r) for r in conn.execute("SELECT * FROM appointments WHERE patient_id = ? ORDER BY scheduled_at ASC", (patient_id,)).fetchall()]
        consents = [dict(r) for r in conn.execute("SELECT * FROM consent_records WHERE patient_id = ?", (patient_id,)).fetchall()]
        prefs = conn.execute("SELECT * FROM user_preferences WHERE user_id = ?", (identity["user_id"],)).fetchone()
        sessions = [
            dict(r)
            for r in conn.execute(
                "SELECT id, device_label, ip_hint, revoked, expires_at, created_at FROM authentication_sessions WHERE user_id = ? ORDER BY created_at DESC",
                (user["sub"],),
            ).fetchall()
        ]
        user_row = conn.execute("SELECT id, email, role, full_name, two_factor_enabled, two_factor_method, account_status FROM users WHERE id = ?", (user["sub"],)).fetchone()
        timeline = [dict(r) for r in conn.execute("SELECT * FROM activity_events WHERE patient_id = ? ORDER BY created_at DESC LIMIT 30", (patient_id,)).fetchall()]
        audits = [dict(r) for r in conn.execute("SELECT * FROM security_audit_logs WHERE patient_id = ? OR actor_id = ? ORDER BY created_at DESC LIMIT 25", (patient_id, user["sub"])).fetchall()]
        pending_reviews = conn.execute("SELECT COUNT(*) FROM risk_observations WHERE patient_id = ? AND status = 'pending'", (patient_id,)).fetchone()[0]
        upcoming_followups = conn.execute("SELECT COUNT(*) FROM follow_ups WHERE patient_id = ? AND completed = 0", (patient_id,)).fetchone()[0]
        clinician_profile = None
        if user.get("role") == "clinician":
            cp = conn.execute("SELECT * FROM clinician_profiles WHERE user_id = ?", (user["sub"],)).fetchone()
            clinician_profile = dict(cp) if cp else None

    full = {
        "patient_id": patient_id,
        "identity": dict(identity),
        "identifiers": identifiers,
        "contact": dict(contact) if contact else {},
        "addresses": addresses,
        "emergency_contacts": emergency,
        "medical_background": dict(med_bg) if med_bg else {},
        "allergies": allergies,
        "conditions": conditions,
        "medications": medications,
        "prescriptions": prescriptions,
        "procedures": procedures,
        "family_history": family,
        "lifestyle": dict(lifestyle) if lifestyle else {},
        "vitals": vitals,
        "immunizations": immunizations,
        "documents": docs,
        "care_team": clinicians,
        "caregivers": caregivers,
        "insurance": insurance,
        "appointments": appointments,
        "consents": consents,
        "preferences": dict(prefs) if prefs else {},
        "account": dict(user_row) if user_row else {},
        "sessions": sessions,
        "timeline": timeline,
        "audit_logs": audits,
        "clinician_profile": clinician_profile,
        "summary_counts": {
            "conditions": len(conditions),
            "allergies": len(allergies),
            "medications": len(medications),
            "documents": len(docs),
            "pending_reviews": pending_reviews,
            "upcoming_followups": upcoming_followups,
        },
    }
    full["completion"] = compute_profile_completion(full)
    return full


@router.get("/full")
def get_full_profile(
    request: Request,
    patient_id: str = DEFAULT_PATIENT_ID,
    user: Dict[str, str] = Depends(get_current_user),
) -> dict:
    enforce_rate_limit(request)
    if user.get("role") == "admin":
        with sqlite_db.connect() as conn:
            audits = [dict(r) for r in conn.execute("SELECT * FROM security_audit_logs ORDER BY created_at DESC LIMIT 40").fetchall()]
            u = conn.execute("SELECT id, email, role, full_name, two_factor_enabled, two_factor_method, account_status FROM users WHERE id = ?", (user["sub"],)).fetchone()
        log_audit(user["sub"], "admin", "admin_metadata_view", "security_audit_logs", "", None, "allowed")
        return {"admin_only": True, "account": dict(u) if u else {}, "audit_logs": audits}

    check_patient_access(user, patient_id, mode="read")
    log_audit(user["sub"], user["role"], "view_full_profile", "patient_profiles", patient_id, patient_id, "allowed")
    return _fetch_full_profile(patient_id, user)


@router.put("/identity")
def update_identity(payload: IdentityUpdate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    ts = now_iso()
    with sqlite_db.connect() as conn:
        conn.execute(
            """
            UPDATE patient_profiles
            SET full_name=?, preferred_name=?, date_of_birth=?, age=?, sex_at_birth=?,
                gender_identity=?, blood_group=?, marital_status=?, nationality=?, primary_language=?, updated_at=?
            WHERE patient_id=?
            """,
            (
                sanitize_text(payload.full_name, 120),
                sanitize_text(payload.preferred_name, 80),
                sanitize_text(payload.date_of_birth, 20),
                payload.age,
                payload.sex_at_birth,
                sanitize_text(payload.gender_identity, 60),
                sanitize_text(payload.blood_group, 12),
                sanitize_text(payload.marital_status, 32),
                sanitize_text(payload.nationality, 60),
                sanitize_text(payload.primary_language, 40),
                ts,
                patient_id,
            ),
        )
    log_activity(patient_id, user["email"], user["role"], "Identity & Demographics", "Updated identity and demographics.")
    return _fetch_full_profile(patient_id, user)


@router.post("/identifiers")
def add_identifier(payload: IdentifierCreate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO patient_identifiers VALUES (?,?,?,?,?,0,?)",
            (f"id-{secrets.token_hex(5)}", patient_id, sanitize_text(payload.id_type, 60), sanitize_text(payload.masked_value, 80), sanitize_text(payload.issuing_authority, 100), now_iso()),
        )
    return _fetch_full_profile(patient_id, user)


@router.put("/contact")
def update_contact_address(payload: ContactAddressUpdate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    ts = now_iso()
    with sqlite_db.connect() as conn:
        conn.execute(
            "UPDATE patient_contacts SET primary_phone=?, secondary_phone=?, email=?, preferred_channel=?, updated_at=? WHERE patient_id=?",
            (sanitize_text(payload.primary_phone, 32), sanitize_text(payload.secondary_phone, 32), sanitize_text(payload.email, 160), sanitize_text(payload.preferred_channel, 40), ts, patient_id),
        )
        addr = conn.execute("SELECT id FROM patient_addresses WHERE patient_id=? LIMIT 1", (patient_id,)).fetchone()
        if addr:
            conn.execute(
                "UPDATE patient_addresses SET address_type=?, line1=?, line2=?, city=?, state=?, postal_code=?, country=?, updated_at=? WHERE id=?",
                (payload.address_type, sanitize_text(payload.line1, 160), sanitize_text(payload.line2, 160), sanitize_text(payload.city, 80), sanitize_text(payload.state, 80), sanitize_text(payload.postal_code, 20), sanitize_text(payload.country, 60), ts, addr["id"]),
            )
    log_activity(patient_id, user["email"], user["role"], "Contact & Address", "Updated phone, email, and residential address.")
    return _fetch_full_profile(patient_id, user)


# Emergency Contacts CRUD + Archive
@router.post("/emergency-contacts")
def create_emergency_contact(payload: EmergencyContactIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO emergency_contacts VALUES (?,?,?,?,?,?,?,?,?,?,0,?)",
            (f"ec-{secrets.token_hex(5)}", patient_id, sanitize_text(payload.contact_name, 120), sanitize_text(payload.relationship, 60), sanitize_text(payload.primary_phone, 32), sanitize_text(payload.alternate_phone, 32), sanitize_text(payload.email, 160), payload.priority_order, int(payload.can_receive_alerts), sanitize_text(payload.notes, 300), now_iso()),
        )
    log_activity(patient_id, user["email"], user["role"], "Emergency Contacts", f"Added emergency contact {payload.contact_name}.")
    return _fetch_full_profile(patient_id, user)


@router.put("/emergency-contacts/{item_id}")
def update_emergency_contact(item_id: str, payload: EmergencyContactIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "UPDATE emergency_contacts SET contact_name=?, relationship=?, primary_phone=?, alternate_phone=?, email=?, priority_order=?, can_receive_alerts=?, notes=?, updated_at=? WHERE id=? AND patient_id=?",
            (sanitize_text(payload.contact_name, 120), sanitize_text(payload.relationship, 60), sanitize_text(payload.primary_phone, 32), sanitize_text(payload.alternate_phone, 32), sanitize_text(payload.email, 160), payload.priority_order, int(payload.can_receive_alerts), sanitize_text(payload.notes, 300), now_iso(), item_id, patient_id),
        )
    return _fetch_full_profile(patient_id, user)


@router.delete("/emergency-contacts/{item_id}")
def archive_emergency_contact(item_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute("UPDATE emergency_contacts SET archived=1, updated_at=? WHERE id=? AND patient_id=?", (now_iso(), item_id, patient_id))
    return _fetch_full_profile(patient_id, user)


# Medical Background
@router.put("/medical-background")
def update_medical_background(payload: MedicalBackgroundUpdate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "UPDATE medical_histories SET summary_notes=?, blood_transfusion_pref=?, organ_donor_status=?, mobility_status=?, hospitalization_history=?, updated_at=? WHERE patient_id=?",
            (sanitize_text(payload.summary_notes, 1500), sanitize_text(payload.blood_transfusion_pref, 100), sanitize_text(payload.organ_donor_status, 60), sanitize_text(payload.mobility_status, 80), sanitize_text(payload.hospitalization_history, 1000), now_iso(), patient_id),
        )
    log_activity(patient_id, user["email"], user["role"], "Medical Background", "Updated medical background summary.")
    return _fetch_full_profile(patient_id, user)


# Allergies CRUD
@router.post("/allergies")
def add_allergy(payload: AllergyIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    src = "clinician_confirmed" if user["role"] == "clinician" else "patient_provided"
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO allergies VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (f"alg-{secrets.token_hex(5)}", patient_id, sanitize_text(payload.allergen, 120), payload.category, sanitize_text(payload.reaction, 200), payload.severity, payload.onset_date, payload.status, src, int(user["role"] == "clinician"), now_iso()),
        )
    log_activity(patient_id, user["email"], user["role"], "Allergies", f"Recorded allergy: {payload.allergen}.", src)
    return _fetch_full_profile(patient_id, user)


@router.put("/allergies/{item_id}")
def update_allergy(item_id: str, payload: AllergyIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "UPDATE allergies SET allergen=?, category=?, reaction=?, severity=?, onset_date=?, status=?, updated_at=? WHERE id=? AND patient_id=?",
            (sanitize_text(payload.allergen, 120), payload.category, sanitize_text(payload.reaction, 200), payload.severity, payload.onset_date, payload.status, now_iso(), item_id, patient_id),
        )
    return _fetch_full_profile(patient_id, user)


@router.delete("/allergies/{item_id}")
def archive_allergy(item_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute("UPDATE allergies SET status='Archived', updated_at=? WHERE id=? AND patient_id=?", (now_iso(), item_id, patient_id))
    return _fetch_full_profile(patient_id, user)


# Conditions CRUD
@router.post("/conditions")
def add_condition(payload: ConditionIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    src = "clinician_confirmed" if user["role"] == "clinician" else "patient_provided"
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO conditions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (f"cnd-{secrets.token_hex(5)}", patient_id, sanitize_text(payload.condition_name, 160), sanitize_text(payload.clinical_code, 32), payload.onset_date, payload.clinical_status, payload.severity, sanitize_text(payload.notes, 600), src, int(user["role"] == "clinician"), now_iso()),
        )
    log_activity(patient_id, user["email"], user["role"], "Conditions", f"Added condition: {payload.condition_name}.", src)
    return _fetch_full_profile(patient_id, user)


@router.put("/conditions/{item_id}")
def update_condition(item_id: str, payload: ConditionIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "UPDATE conditions SET condition_name=?, clinical_code=?, onset_date=?, clinical_status=?, severity=?, notes=?, updated_at=? WHERE id=? AND patient_id=?",
            (sanitize_text(payload.condition_name, 160), sanitize_text(payload.clinical_code, 32), payload.onset_date, payload.clinical_status, payload.severity, sanitize_text(payload.notes, 600), now_iso(), item_id, patient_id),
        )
    return _fetch_full_profile(patient_id, user)


@router.delete("/conditions/{item_id}")
def archive_condition(item_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute("UPDATE conditions SET clinical_status='Archived', updated_at=? WHERE id=? AND patient_id=?", (now_iso(), item_id, patient_id))
    return _fetch_full_profile(patient_id, user)


# Medications CRUD
@router.post("/medications")
def add_medication(payload: MedicationIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    src = "clinician_confirmed" if user["role"] == "clinician" else "patient_provided"
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO medications VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"med-{secrets.token_hex(5)}", patient_id, sanitize_text(payload.medication_name, 160), sanitize_text(payload.dosage, 80), payload.route, sanitize_text(payload.frequency, 80), payload.start_date, payload.end_date, sanitize_text(payload.prescriber, 120), payload.status, src, int(user["role"] == "clinician"), now_iso()),
        )
    log_activity(patient_id, user["email"], user["role"], "Medications", f"Added medication: {payload.medication_name}.", src)
    return _fetch_full_profile(patient_id, user)


@router.put("/medications/{item_id}")
def update_medication(item_id: str, payload: MedicationIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "UPDATE medications SET medication_name=?, dosage=?, route=?, frequency=?, start_date=?, end_date=?, prescriber=?, status=?, updated_at=? WHERE id=? AND patient_id=?",
            (sanitize_text(payload.medication_name, 160), sanitize_text(payload.dosage, 80), payload.route, sanitize_text(payload.frequency, 80), payload.start_date, payload.end_date, sanitize_text(payload.prescriber, 120), payload.status, now_iso(), item_id, patient_id),
        )
    return _fetch_full_profile(patient_id, user)


@router.delete("/medications/{item_id}")
def archive_medication(item_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute("UPDATE medications SET status='Archived', updated_at=? WHERE id=? AND patient_id=?", (now_iso(), item_id, patient_id))
    return _fetch_full_profile(patient_id, user)


# Procedures CRUD
@router.post("/procedures")
def add_procedure(payload: ProcedureIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO procedures VALUES (?,?,?,?,?,?,?,?,?,0,?)",
            (f"proc-{secrets.token_hex(5)}", patient_id, sanitize_text(payload.procedure_name, 160), payload.procedure_date, sanitize_text(payload.facility, 120), sanitize_text(payload.clinician_name, 120), sanitize_text(payload.indication, 200), sanitize_text(payload.outcome_notes, 500), "patient_provided", int(user["role"] == "clinician"), now_iso()),
        )
    return _fetch_full_profile(patient_id, user)


@router.put("/procedures/{item_id}")
def update_procedure(item_id: str, payload: ProcedureIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "UPDATE procedures SET procedure_name=?, procedure_date=?, facility=?, clinician_name=?, indication=?, outcome_notes=?, updated_at=? WHERE id=? AND patient_id=?",
            (sanitize_text(payload.procedure_name, 160), payload.procedure_date, sanitize_text(payload.facility, 120), sanitize_text(payload.clinician_name, 120), sanitize_text(payload.indication, 200), sanitize_text(payload.outcome_notes, 500), now_iso(), item_id, patient_id),
        )
    return _fetch_full_profile(patient_id, user)


@router.delete("/procedures/{item_id}")
def archive_procedure(item_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute("UPDATE procedures SET archived=1, updated_at=? WHERE id=? AND patient_id=?", (now_iso(), item_id, patient_id))
    return _fetch_full_profile(patient_id, user)


# Family History CRUD
@router.post("/family-history")
def add_family_history(payload: FamilyHistoryIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO family_histories VALUES (?,?,?,?,?,?,?,0,?)",
            (f"fam-{secrets.token_hex(5)}", patient_id, sanitize_text(payload.relationship, 60), sanitize_text(payload.condition_name, 160), payload.age_at_diagnosis, sanitize_text(payload.living_status, 40), sanitize_text(payload.notes, 400), "patient_provided", now_iso()),
        )
    return _fetch_full_profile(patient_id, user)


@router.delete("/family-history/{item_id}")
def archive_family_history(item_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute("UPDATE family_histories SET archived=1, updated_at=? WHERE id=? AND patient_id=?", (now_iso(), item_id, patient_id))
    return _fetch_full_profile(patient_id, user)


# Lifestyle Update
@router.put("/lifestyle")
def update_lifestyle(payload: LifestyleUpdate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "UPDATE lifestyle_records SET tobacco_use=?, alcohol_use=?, physical_activity=?, diet_pattern=?, sleep_hours_avg=?, occupation_exposures=?, notes=?, updated_at=? WHERE patient_id=?",
            (payload.tobacco_use, payload.alcohol_use, payload.physical_activity, payload.diet_pattern, payload.sleep_hours_avg, sanitize_text(payload.occupation_exposures, 200), sanitize_text(payload.notes, 400), now_iso(), patient_id),
        )
    log_activity(patient_id, user["email"], user["role"], "Lifestyle", "Updated lifestyle and social history.")
    return _fetch_full_profile(patient_id, user)


# Vitals
@router.post("/vitals")
def add_vital(payload: VitalIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    bmi = None
    if payload.height_cm and payload.weight_kg and payload.height_cm > 0:
        bmi = round(payload.weight_kg / ((payload.height_cm / 100.0) ** 2), 1)
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO vital_measurements VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"vit-{secrets.token_hex(5)}", patient_id, now_iso(), payload.height_cm, payload.weight_kg, bmi, payload.bp_systolic, payload.bp_diastolic, payload.pulse_bpm, payload.spo2_pct, payload.temp_c, payload.resp_rate, payload.device_source, sanitize_text(payload.signal_quality, 60), sanitize_text(payload.confidence_level, 60), sanitize_text(payload.notes, 300)),
        )
    log_activity(patient_id, user["email"], user["role"], "Vitals", f"Recorded vital measurements ({payload.device_source}).")
    return _fetch_full_profile(patient_id, user)


# Immunizations
@router.post("/immunizations")
def add_immunization(payload: ImmunizationIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO immunizations VALUES (?,?,?,?,?,?,?,?,0,?)",
            (f"imm-{secrets.token_hex(5)}", patient_id, sanitize_text(payload.vaccine_name, 160), sanitize_text(payload.dose_number, 40), payload.administered_date, payload.next_due_date, sanitize_text(payload.provider_facility, 120), sanitize_text(payload.lot_number, 60), int(user["role"] == "clinician"), now_iso()),
        )
    return _fetch_full_profile(patient_id, user)


@router.delete("/immunizations/{item_id}")
def archive_immunization(item_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute("UPDATE immunizations SET archived=1, updated_at=? WHERE id=? AND patient_id=?", (now_iso(), item_id, patient_id))
    return _fetch_full_profile(patient_id, user)


# Care Team & Caregiver Authorizations
@router.post("/care-team")
def connect_clinician(payload: ClinicianAssignmentIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    exp = (datetime.now(timezone.utc) + timedelta(days=payload.expires_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with sqlite_db.connect() as conn:
        cln = conn.execute("SELECT clinician_id FROM clinician_profiles WHERE clinician_id = ?", (payload.clinician_id,)).fetchone()
        if not cln:
            raise HTTPException(status_code=404, detail="Clinician profile not found.")
        conn.execute(
            "INSERT INTO patient_clinician_assignments VALUES (?,?,?,?,?,'active',?,?)",
            (f"asg-{secrets.token_hex(5)}", patient_id, payload.clinician_id, sanitize_text(payload.relationship_role, 80), sanitize_text(payload.permission_scope, 60), exp, now_iso()),
        )
    log_activity(patient_id, user["email"], user["role"], "Care Team", f"Connected clinician {payload.clinician_id}.")
    return _fetch_full_profile(patient_id, user)


@router.delete("/care-team/{assignment_id}")
def revoke_clinician(assignment_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute("UPDATE patient_clinician_assignments SET status='revoked' WHERE id=? AND patient_id=?", (assignment_id, patient_id))
    return _fetch_full_profile(patient_id, user)


@router.post("/caregivers")
def authorize_caregiver(payload: CaregiverAuthIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    exp = (datetime.now(timezone.utc) + timedelta(days=payload.expires_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    cg_id = f"CG-{secrets.token_hex(4)}"
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO caregiver_profiles VALUES (?,NULL,?,?,?,?)",
            (cg_id, sanitize_text(payload.full_name, 120), sanitize_text(payload.relationship, 60), sanitize_text(payload.phone, 32), sanitize_text(payload.email, 160)),
        )
        conn.execute(
            "INSERT INTO caregiver_authorizations VALUES (?,?,?,?,'active',?,?)",
            (f"cga-{secrets.token_hex(5)}", patient_id, cg_id, payload.permission_scope, exp, now_iso()),
        )
    log_activity(patient_id, user["email"], user["role"], "Care Team", f"Authorized caregiver {payload.full_name} ({payload.permission_scope}).")
    return _fetch_full_profile(patient_id, user)


@router.delete("/caregivers/{auth_id}")
def revoke_caregiver(auth_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute("UPDATE caregiver_authorizations SET status='revoked' WHERE id=? AND patient_id=?", (auth_id, patient_id))
    return _fetch_full_profile(patient_id, user)


# Insurance CRUD
@router.post("/insurance")
def add_insurance(payload: InsuranceIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO insurance_records VALUES (?,?,?,?,?,?,?,?,?,0,?)",
            (f"ins-{secrets.token_hex(5)}", patient_id, sanitize_text(payload.provider_name, 120), sanitize_text(payload.plan_name, 120), sanitize_text(payload.masked_policy_number, 60), sanitize_text(payload.policy_holder, 120), sanitize_text(payload.coverage_type, 60), payload.valid_from, payload.valid_until, sanitize_text(payload.emergency_helpline, 40), now_iso()),
        )
    return _fetch_full_profile(patient_id, user)


@router.delete("/insurance/{item_id}")
def archive_insurance(item_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute("UPDATE insurance_records SET archived=1, updated_at=? WHERE id=? AND patient_id=?", (now_iso(), item_id, patient_id))
    return _fetch_full_profile(patient_id, user)


# Appointments CRUD
@router.post("/appointments")
def add_appointment(payload: AppointmentIn, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO appointments VALUES (?,?,?,?,?,?,?,?,?,?)",
            (f"apt-{secrets.token_hex(5)}", patient_id, "CLN-DR-09", sanitize_text(payload.title, 160), payload.visit_mode, sanitize_text(payload.scheduled_at, 40), sanitize_text(payload.location, 120), payload.status, sanitize_text(payload.notes, 400), now_iso()),
        )
    return _fetch_full_profile(patient_id, user)


@router.patch("/appointments/{apt_id}")
def update_appointment_status(apt_id: str, status: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    if status not in ("Upcoming", "Completed", "Cancelled"):
        raise HTTPException(status_code=400, detail="Invalid appointment status.")
    with sqlite_db.connect() as conn:
        conn.execute("UPDATE appointments SET status=?, updated_at=? WHERE id=? AND patient_id=?", (status, now_iso(), apt_id, patient_id))
    return _fetch_full_profile(patient_id, user)


# Consent & Privacy
@router.patch("/consents/{consent_id}")
def update_consent(consent_id: str, payload: ConsentUpdate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="write")
    exp = ""
    if payload.granted and payload.expires_days:
        exp = (datetime.now(timezone.utc) + timedelta(days=payload.expires_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with sqlite_db.connect() as conn:
        conn.execute("UPDATE consent_records SET granted=?, expires_at=?, updated_at=? WHERE id=? AND patient_id=?", (int(payload.granted), exp, now_iso(), consent_id, patient_id))
    log_activity(patient_id, user["email"], user["role"], "Consent & Privacy", f"{'Granted' if payload.granted else 'Withdrew'} consent ({consent_id}).")
    return _fetch_full_profile(patient_id, user)


# Preferences, 2FA, Password & Session Revocation
@router.put("/preferences")
def update_preferences(payload: PreferencesUpdate, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    ts = now_iso()
    with sqlite_db.connect() as conn:
        conn.execute(
            """
            UPDATE user_preferences
            SET preferred_language=?, communication_channel=?, compact_density=?, high_contrast=?,
                font_scale=?, notify_documents=?, notify_reviews=?, notify_followups=?, updated_at=?
            WHERE user_id=?
            """,
            (payload.preferred_language, payload.communication_channel, int(payload.compact_density), int(payload.high_contrast), payload.font_scale, int(payload.notify_documents), int(payload.notify_reviews), int(payload.notify_followups), ts, user["sub"]),
        )
    return _fetch_full_profile(patient_id, user)


@router.post("/account/two-factor")
def toggle_two_factor(payload: TwoFactorToggleRequest, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    with sqlite_db.connect() as conn:
        conn.execute(
            "UPDATE users SET two_factor_enabled=?, two_factor_method=?, updated_at=? WHERE id=?",
            (int(payload.enabled), payload.method if payload.enabled else "none", now_iso(), user["sub"]),
        )
    log_audit(user["sub"], user["role"], "toggle_2fa", "users", user["sub"], patient_id, "allowed")
    return _fetch_full_profile(patient_id, user)


@router.post("/account/password")
def change_password(payload: PasswordChangeRequest, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    with sqlite_db.connect() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id=?", (user["sub"],)).fetchone()
        if not row or not verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")
        conn.execute("UPDATE users SET password_hash=?, updated_at=? WHERE id=?", (hash_password(payload.new_password), now_iso(), user["sub"]))
    return {"status": "password_updated"}


@router.post("/sessions/{session_id}/revoke")
def revoke_session(session_id: str, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    with sqlite_db.connect() as conn:
        cur = conn.execute("UPDATE authentication_sessions SET revoked=1 WHERE id=? AND user_id=?", (session_id, user["sub"]))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Session not found.")
    return _fetch_full_profile(patient_id, user)


# Clinician-Only Operations (Verification & Missing Info Request)
@router.post("/clinician/verify")
def clinician_verify_record(payload: ClinicianVerifyRecord, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    require_clinician(user)
    check_patient_access(user, patient_id, mode="write")
    ts = now_iso()
    with sqlite_db.connect() as conn:
        if payload.table == "patient_profiles":
            status = "clinician_verified" if payload.verified else "unverified"
            conn.execute("UPDATE patient_profiles SET verification_status=?, updated_at=? WHERE patient_id=?", (status, ts, patient_id))
        else:
            src_col = "source" if payload.table in ("allergies", "conditions", "medications", "procedures", "medical_histories") else None
            if src_col:
                conn.execute(f"UPDATE {payload.table} SET verified_by_clinician=?, {src_col}=?, updated_at=? WHERE id=? AND patient_id=?", (int(payload.verified), "clinician_confirmed" if payload.verified else "patient_provided", ts, payload.record_id, patient_id))
            else:
                conn.execute(f"UPDATE {payload.table} SET verified_by_clinician=?, updated_at=? WHERE id=? AND patient_id=?", (int(payload.verified), ts, payload.record_id, patient_id))
    log_activity(patient_id, user["email"], "clinician", "Clinical Verification", f"Verified {payload.table} ({payload.record_id}). {payload.note}", "clinician_confirmed")
    return _fetch_full_profile(patient_id, user)


@router.post("/clinician/request-missing-info")
def clinician_request_missing_info(payload: MissingInfoRequest, patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    require_clinician(user)
    check_patient_access(user, patient_id, mode="read")
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO notifications VALUES (?,?,?,?,?,'profile',0,?)",
            (f"notif-{secrets.token_hex(5)}", patient_id, f"Missing info requested: {sanitize_text(payload.section, 60)}", sanitize_text(payload.message, 400), "Clinician Request", now_iso()),
        )
    log_activity(patient_id, user["email"], "clinician", payload.section, f"Requested missing info: {payload.message}", "clinician_confirmed")
    return {"status": "requested"}


# Permitted Data Export
@router.get("/export")
def export_permitted_profile(patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="read")
    data = _fetch_full_profile(patient_id, user)
    log_audit(user["sub"], user["role"], "export_profile", "patient_profiles", patient_id, patient_id, "allowed")
    return {
        "exported_at": now_iso(),
        "exported_by_role": user["role"],
        "disclaimer": "SUB ROSA clinical support export. Verify clinical accuracy with a qualified professional.",
        "profile": data,
    }
