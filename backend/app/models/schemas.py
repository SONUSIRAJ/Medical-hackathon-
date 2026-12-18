from typing import List, Literal, Optional
from pydantic import BaseModel, Field

ProvenanceTag = Literal[
    "patient_provided",
    "extracted",
    "evidence_supported",
    "ai_suggested",
    "clinician_confirmed",
]

UserRole = Literal["patient", "clinician", "caregiver", "admin"]


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=6, max_length=128)
    role: Literal["patient", "clinician", "caregiver"] = "patient"
    consent_acknowledged: bool = True


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=1, max_length=128)
    role: Optional[UserRole] = None


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=6, max_length=128)


class TwoFactorToggleRequest(BaseModel):
    enabled: bool
    method: Literal["none", "authenticator_app", "sms_otp"] = "authenticator_app"


class IdentityUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    preferred_name: str = Field(default="", max_length=80)
    date_of_birth: str = Field(default="", max_length=20)
    age: Optional[int] = Field(default=None, ge=0, le=125)
    sex_at_birth: Literal["Male", "Female", "Intersex", "Prefer not to say"] = "Male"
    gender_identity: str = Field(default="", max_length=60)
    blood_group: str = Field(default="", max_length=12)
    marital_status: str = Field(default="", max_length=32)
    nationality: str = Field(default="Indian", max_length=60)
    primary_language: str = Field(default="English", max_length=40)


class IdentifierCreate(BaseModel):
    id_type: str = Field(min_length=2, max_length=60)
    masked_value: str = Field(min_length=3, max_length=80)
    issuing_authority: str = Field(default="", max_length=100)


class ContactAddressUpdate(BaseModel):
    primary_phone: str = Field(min_length=6, max_length=32)
    secondary_phone: str = Field(default="", max_length=32)
    email: str = Field(min_length=5, max_length=160)
    preferred_channel: str = Field(default="Phone & In-App", max_length=40)
    address_type: str = Field(default="Home", max_length=30)
    line1: str = Field(min_length=2, max_length=160)
    line2: str = Field(default="", max_length=160)
    city: str = Field(min_length=2, max_length=80)
    state: str = Field(min_length=2, max_length=80)
    postal_code: str = Field(min_length=3, max_length=20)
    country: str = Field(default="India", max_length=60)


class EmergencyContactIn(BaseModel):
    contact_name: str = Field(min_length=2, max_length=120)
    relationship: str = Field(min_length=2, max_length=60)
    primary_phone: str = Field(min_length=6, max_length=32)
    alternate_phone: str = Field(default="", max_length=32)
    email: str = Field(default="", max_length=160)
    priority_order: int = Field(default=1, ge=1, le=10)
    can_receive_alerts: bool = True
    notes: str = Field(default="", max_length=300)


class MedicalBackgroundUpdate(BaseModel):
    summary_notes: str = Field(default="", max_length=1500)
    blood_transfusion_pref: str = Field(default="Standard medical care", max_length=100)
    organ_donor_status: str = Field(default="Not specified", max_length=60)
    mobility_status: str = Field(default="Independent", max_length=80)
    hospitalization_history: str = Field(default="", max_length=1000)


class AllergyIn(BaseModel):
    allergen: str = Field(min_length=2, max_length=120)
    category: Literal["Medication", "Food", "Environmental", "Contrast/Latex", "Other"] = "Medication"
    reaction: str = Field(min_length=2, max_length=200)
    severity: Literal["Mild", "Moderate", "Severe", "Life-Threatening"] = "Moderate"
    onset_date: str = Field(default="", max_length=20)
    status: Literal["Active", "Resolved", "Archived"] = "Active"


class ConditionIn(BaseModel):
    condition_name: str = Field(min_length=2, max_length=160)
    clinical_code: str = Field(default="", max_length=32)
    onset_date: str = Field(default="", max_length=20)
    clinical_status: Literal["Active", "Chronic", "In Remission", "Resolved", "Archived"] = "Active"
    severity: str = Field(default="Moderate", max_length=40)
    notes: str = Field(default="", max_length=600)


class MedicationIn(BaseModel):
    medication_name: str = Field(min_length=2, max_length=160)
    dosage: str = Field(min_length=1, max_length=80)
    route: str = Field(default="Oral", max_length=40)
    frequency: str = Field(min_length=1, max_length=80)
    start_date: str = Field(default="", max_length=20)
    end_date: str = Field(default="", max_length=20)
    prescriber: str = Field(default="", max_length=120)
    status: Literal["Active", "Completed", "Paused", "Archived"] = "Active"


class ProcedureIn(BaseModel):
    procedure_name: str = Field(min_length=2, max_length=160)
    procedure_date: str = Field(default="", max_length=20)
    facility: str = Field(default="", max_length=120)
    clinician_name: str = Field(default="", max_length=120)
    indication: str = Field(default="", max_length=200)
    outcome_notes: str = Field(default="", max_length=500)


class FamilyHistoryIn(BaseModel):
    relationship: str = Field(min_length=2, max_length=60)
    condition_name: str = Field(min_length=2, max_length=160)
    age_at_diagnosis: Optional[int] = Field(default=None, ge=0, le=120)
    living_status: str = Field(default="Living", max_length=40)
    notes: str = Field(default="", max_length=400)


class LifestyleUpdate(BaseModel):
    tobacco_use: str = Field(default="Never", max_length=60)
    alcohol_use: str = Field(default="None", max_length=60)
    physical_activity: str = Field(default="Moderate", max_length=80)
    diet_pattern: str = Field(default="Balanced", max_length=80)
    sleep_hours_avg: Optional[float] = Field(default=7.0, ge=0, le=24)
    occupation_exposures: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=400)


class VitalIn(BaseModel):
    height_cm: Optional[float] = Field(default=None, ge=30, le=260)
    weight_kg: Optional[float] = Field(default=None, ge=1, le=350)
    bp_systolic: Optional[int] = Field(default=None, ge=50, le=280)
    bp_diastolic: Optional[int] = Field(default=None, ge=30, le=180)
    pulse_bpm: Optional[int] = Field(default=None, ge=30, le=230)
    spo2_pct: Optional[int] = Field(default=None, ge=50, le=100)
    temp_c: Optional[float] = Field(default=None, ge=32, le=43)
    resp_rate: Optional[int] = Field(default=None, ge=6, le=60)
    device_source: Literal["manual_entry", "validated_device", "rppg_estimate"] = "manual_entry"
    signal_quality: str = Field(default="", max_length=60)
    confidence_level: str = Field(default="", max_length=60)
    notes: str = Field(default="", max_length=300)


class ImmunizationIn(BaseModel):
    vaccine_name: str = Field(min_length=2, max_length=160)
    dose_number: str = Field(default="", max_length=40)
    administered_date: str = Field(default="", max_length=20)
    next_due_date: str = Field(default="", max_length=20)
    provider_facility: str = Field(default="", max_length=120)
    lot_number: str = Field(default="", max_length=60)


class ClinicianAssignmentIn(BaseModel):
    clinician_id: str = Field(default="CLN-DR-09", max_length=60)
    relationship_role: str = Field(default="Consulting Clinician", max_length=80)
    permission_scope: str = Field(default="read_review_verify", max_length=60)
    expires_days: int = Field(default=90, ge=1, le=3650)


class CaregiverAuthIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    relationship: str = Field(min_length=2, max_length=60)
    phone: str = Field(min_length=6, max_length=32)
    email: str = Field(default="", max_length=160)
    permission_scope: Literal["view_summary", "upload_documents", "full_assist"] = "view_summary"
    expires_days: int = Field(default=30, ge=1, le=365)


class InsuranceIn(BaseModel):
    provider_name: str = Field(min_length=2, max_length=120)
    plan_name: str = Field(default="", max_length=120)
    masked_policy_number: str = Field(min_length=3, max_length=60)
    policy_holder: str = Field(min_length=2, max_length=120)
    coverage_type: str = Field(default="Family Floater", max_length=60)
    valid_from: str = Field(default="", max_length=20)
    valid_until: str = Field(default="", max_length=20)
    emergency_helpline: str = Field(default="", max_length=40)


class AppointmentIn(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    visit_mode: Literal["In-Person", "Telehealth", "Lab Visit"] = "In-Person"
    scheduled_at: str = Field(min_length=4, max_length=40)
    location: str = Field(default="", max_length=120)
    status: Literal["Upcoming", "Completed", "Cancelled"] = "Upcoming"
    notes: str = Field(default="", max_length=400)


class ConsentUpdate(BaseModel):
    granted: bool
    expires_days: Optional[int] = Field(default=180, ge=1, le=3650)


class PreferencesUpdate(BaseModel):
    preferred_language: Literal["en", "hi", "te", "ta"] = "en"
    communication_channel: str = Field(default="in_app", max_length=40)
    compact_density: bool = False
    high_contrast: bool = False
    font_scale: Literal["standard", "large"] = "standard"
    notify_documents: bool = True
    notify_reviews: bool = True
    notify_followups: bool = True


class ClinicianVerifyRecord(BaseModel):
    table: Literal["patient_profiles", "allergies", "conditions", "medications", "procedures", "immunizations", "medical_histories"]
    record_id: str
    verified: bool
    note: str = Field(default="", max_length=400)


class MissingInfoRequest(BaseModel):
    section: str = Field(min_length=2, max_length=80)
    message: str = Field(min_length=3, max_length=400)


class PatientProfileUpdate(BaseModel):
    fullName: str = Field(min_length=2, max_length=120)
    age: int = Field(ge=1, le=120)
    sex: Literal["Male", "Female", "Other"]
    bloodGroup: str = Field(default="", max_length=12)
    phone: str = Field(min_length=6, max_length=32)
    preferredLanguage: str = Field(default="English", max_length=32)
    emergencyContact: str = Field(default="", max_length=160)
    allergies: str = Field(default="", max_length=300)
    chronicConditions: str = Field(default="", max_length=600)


class SymptomEntryCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    duration: str = Field(min_length=1, max_length=80)
    severity: str = Field(min_length=2, max_length=60)
    notes: str = Field(default="", max_length=1000)


class PrescriptionCreate(BaseModel):
    medication: str = Field(min_length=2, max_length=160)
    dosage: str = Field(min_length=1, max_length=100)
    frequency: str = Field(min_length=1, max_length=100)
    duration: str = Field(default="As prescribed", max_length=80)
    instruction: str = Field(min_length=2, max_length=400)
    morning: bool = False
    afternoon: bool = False
    night: bool = False
    prn: bool = False
    source_doc_id: Optional[str] = None


class PrescriptionUpdate(BaseModel):
    medication: Optional[str] = Field(default=None, min_length=2, max_length=160)
    dosage: Optional[str] = Field(default=None, min_length=1, max_length=100)
    frequency: Optional[str] = Field(default=None, min_length=1, max_length=100)
    duration: Optional[str] = Field(default=None, max_length=80)
    instruction: Optional[str] = Field(default=None, min_length=2, max_length=400)
    verified: Optional[bool] = None


class ObservationDecision(BaseModel):
    status: Literal["pending", "confirmed", "dismissed"]
    clinicianNote: str = Field(default="", max_length=600)


class FollowUpCreate(BaseModel):
    text: str = Field(min_length=3, max_length=300)


class RppgLogCreate(BaseModel):
    bpm: int = Field(ge=35, le=220)
    sqi: str = Field(min_length=2, max_length=60)
    mode: str = Field(min_length=2, max_length=80)
    referenceBpm: Optional[int] = Field(default=None, ge=35, le=220)


class AssistantQuery(BaseModel):
    message: str = Field(min_length=1, max_length=600)
    language: Literal["en", "hi", "te"] = "en"
    conversation_id: Optional[str] = None
    patient_id: str = "PT-SR-0042"


class MemoryCreate(BaseModel):
    category: str = Field(default="preference", max_length=40)
    memory: str = Field(min_length=2, max_length=400)
    patient_id: str = "PT-SR-0042"


class MemoryUpdate(BaseModel):
    memory: str = Field(min_length=2, max_length=400)


class RagSearchQuery(BaseModel):
    query: str = Field(min_length=1, max_length=400)
    patient_id: str = "PT-SR-0042"
    limit: int = Field(default=5, ge=1, le=12)
