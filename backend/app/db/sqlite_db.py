"""
Normalized Relational SQLite Database Engine for SUB ROSA Backend.

Implements all 30 normalized tables with foreign keys, indexes, constraints,
transactions, and clean synthetic demo seeding tied to unified patient_id.
"""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Optional

ROOT_DIR = Path(__file__).resolve().parents[3]
RUNTIME_DIR = ROOT_DIR / "backend" / "runtime_data"
UPLOAD_DIR = RUNTIME_DIR / "uploads"
DEFAULT_DB_PATH = RUNTIME_DIR / "subrosa.db"

SQLITE_SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('patient', 'clinician', 'caregiver', 'admin')),
  full_name TEXT NOT NULL,
  two_factor_enabled INTEGER NOT NULL DEFAULT 0,
  two_factor_method TEXT DEFAULT 'none',
  account_status TEXT NOT NULL DEFAULT 'active',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS authentication_sessions (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  device_label TEXT NOT NULL,
  ip_hint TEXT,
  revoked INTEGER NOT NULL DEFAULT 0,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_preferences (
  user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  preferred_language TEXT NOT NULL DEFAULT 'en',
  communication_channel TEXT NOT NULL DEFAULT 'in_app',
  compact_density INTEGER NOT NULL DEFAULT 0,
  high_contrast INTEGER NOT NULL DEFAULT 0,
  font_scale TEXT NOT NULL DEFAULT 'standard',
  notify_documents INTEGER NOT NULL DEFAULT 1,
  notify_reviews INTEGER NOT NULL DEFAULT 1,
  notify_followups INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS patient_profiles (
  patient_id TEXT PRIMARY KEY,
  user_id TEXT UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  full_name TEXT NOT NULL,
  preferred_name TEXT DEFAULT '',
  date_of_birth TEXT DEFAULT '',
  age INTEGER CHECK (age IS NULL OR (age >= 0 AND age <= 125)),
  sex_at_birth TEXT DEFAULT 'Male',
  gender_identity TEXT DEFAULT '',
  blood_group TEXT DEFAULT '',
  marital_status TEXT DEFAULT '',
  nationality TEXT DEFAULT 'Indian',
  primary_language TEXT NOT NULL DEFAULT 'English',
  profile_status TEXT NOT NULL DEFAULT 'active',
  verification_status TEXT NOT NULL DEFAULT 'partially_verified',
  registered_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS patient_identifiers (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  id_type TEXT NOT NULL,
  masked_value TEXT NOT NULL,
  issuing_authority TEXT DEFAULT '',
  verified INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS patient_contacts (
  id TEXT PRIMARY KEY,
  patient_id TEXT UNIQUE NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  primary_phone TEXT NOT NULL,
  secondary_phone TEXT DEFAULT '',
  email TEXT NOT NULL,
  preferred_channel TEXT NOT NULL DEFAULT 'Phone & In-App',
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS patient_addresses (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  address_type TEXT NOT NULL DEFAULT 'Home',
  line1 TEXT NOT NULL,
  line2 TEXT DEFAULT '',
  city TEXT NOT NULL,
  state TEXT NOT NULL,
  postal_code TEXT NOT NULL,
  country TEXT NOT NULL DEFAULT 'India',
  is_primary INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS emergency_contacts (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  contact_name TEXT NOT NULL,
  relationship TEXT NOT NULL,
  primary_phone TEXT NOT NULL,
  alternate_phone TEXT DEFAULT '',
  email TEXT DEFAULT '',
  priority_order INTEGER NOT NULL DEFAULT 1,
  can_receive_alerts INTEGER NOT NULL DEFAULT 1,
  notes TEXT DEFAULT '',
  archived INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS medical_histories (
  id TEXT PRIMARY KEY,
  patient_id TEXT UNIQUE NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  summary_notes TEXT DEFAULT '',
  blood_transfusion_pref TEXT DEFAULT 'Standard medical care',
  organ_donor_status TEXT DEFAULT 'Not specified',
  mobility_status TEXT DEFAULT 'Independent',
  hospitalization_history TEXT DEFAULT '',
  source TEXT NOT NULL DEFAULT 'patient_provided',
  verified_by_clinician INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS allergies (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  allergen TEXT NOT NULL,
  category TEXT NOT NULL,
  reaction TEXT NOT NULL,
  severity TEXT NOT NULL,
  onset_date TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'Active',
  source TEXT NOT NULL DEFAULT 'patient_provided',
  verified_by_clinician INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conditions (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  condition_name TEXT NOT NULL,
  clinical_code TEXT DEFAULT '',
  onset_date TEXT DEFAULT '',
  clinical_status TEXT NOT NULL DEFAULT 'Active',
  severity TEXT NOT NULL DEFAULT 'Moderate',
  notes TEXT DEFAULT '',
  source TEXT NOT NULL DEFAULT 'patient_provided',
  verified_by_clinician INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS medications (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  medication_name TEXT NOT NULL,
  dosage TEXT NOT NULL,
  route TEXT NOT NULL DEFAULT 'Oral',
  frequency TEXT NOT NULL,
  start_date TEXT DEFAULT '',
  end_date TEXT DEFAULT '',
  prescriber TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'Active',
  source TEXT NOT NULL DEFAULT 'patient_provided',
  verified_by_clinician INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prescriptions (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  source_doc_id TEXT,
  medication TEXT NOT NULL,
  dosage TEXT NOT NULL,
  frequency TEXT NOT NULL,
  duration TEXT DEFAULT 'As prescribed',
  morning INTEGER NOT NULL DEFAULT 0,
  afternoon INTEGER NOT NULL DEFAULT 0,
  night INTEGER NOT NULL DEFAULT 0,
  prn INTEGER NOT NULL DEFAULT 0,
  instruction TEXT NOT NULL,
  verified_by_clinician INTEGER NOT NULL DEFAULT 0,
  provenance TEXT NOT NULL DEFAULT 'extracted',
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS procedures (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  procedure_name TEXT NOT NULL,
  procedure_date TEXT DEFAULT '',
  facility TEXT DEFAULT '',
  clinician_name TEXT DEFAULT '',
  indication TEXT DEFAULT '',
  outcome_notes TEXT DEFAULT '',
  source TEXT NOT NULL DEFAULT 'patient_provided',
  verified_by_clinician INTEGER NOT NULL DEFAULT 0,
  archived INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS family_histories (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  relationship TEXT NOT NULL,
  condition_name TEXT NOT NULL,
  age_at_diagnosis INTEGER,
  living_status TEXT DEFAULT 'Living',
  notes TEXT DEFAULT '',
  source TEXT NOT NULL DEFAULT 'patient_provided',
  archived INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lifestyle_records (
  id TEXT PRIMARY KEY,
  patient_id TEXT UNIQUE NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  tobacco_use TEXT NOT NULL DEFAULT 'Never',
  alcohol_use TEXT NOT NULL DEFAULT 'None',
  physical_activity TEXT NOT NULL DEFAULT 'Moderate (3x/week)',
  diet_pattern TEXT NOT NULL DEFAULT 'Balanced / Mixed',
  sleep_hours_avg REAL DEFAULT 7.0,
  occupation_exposures TEXT DEFAULT 'Office / Low exposure',
  notes TEXT DEFAULT '',
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vital_measurements (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  measured_at TEXT NOT NULL,
  height_cm REAL,
  weight_kg REAL,
  bmi REAL,
  bp_systolic INTEGER,
  bp_diastolic INTEGER,
  pulse_bpm INTEGER,
  spo2_pct INTEGER,
  temp_c REAL,
  resp_rate INTEGER,
  device_source TEXT NOT NULL DEFAULT 'manual_entry',
  signal_quality TEXT DEFAULT '',
  confidence_level TEXT DEFAULT '',
  notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS immunizations (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  vaccine_name TEXT NOT NULL,
  dose_number TEXT DEFAULT '',
  administered_date TEXT DEFAULT '',
  next_due_date TEXT DEFAULT '',
  provider_facility TEXT DEFAULT '',
  lot_number TEXT DEFAULT '',
  verified_by_clinician INTEGER NOT NULL DEFAULT 0,
  archived INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS medical_documents (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  file_name TEXT NOT NULL,
  category TEXT NOT NULL,
  storage_object_path TEXT,
  mime_type TEXT DEFAULT 'application/pdf',
  size_bytes INTEGER NOT NULL DEFAULT 0,
  processing_status TEXT NOT NULL DEFAULT 'processed',
  version INTEGER NOT NULL DEFAULT 1,
  provenance TEXT NOT NULL DEFAULT 'extracted',
  uploaded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_extractions (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES medical_documents(id) ON DELETE CASCADE,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  ocr_engine TEXT DEFAULT '',
  extracted_text TEXT DEFAULT '',
  summary TEXT DEFAULT '',
  missing_info_note TEXT DEFAULT '',
  extracted_fields_json TEXT DEFAULT '[]',
  verified_by_clinician INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS symptoms_entries (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  recorded_date TEXT NOT NULL,
  title TEXT NOT NULL,
  duration TEXT NOT NULL,
  severity TEXT NOT NULL,
  notes TEXT DEFAULT '',
  provenance TEXT NOT NULL DEFAULT 'patient_provided',
  status TEXT NOT NULL DEFAULT 'Active'
);

CREATE TABLE IF NOT EXISTS risk_observations (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  source_doc_id TEXT REFERENCES medical_documents(id) ON DELETE SET NULL,
  title TEXT NOT NULL,
  severity TEXT NOT NULL DEFAULT 'review_priority',
  provenance TEXT NOT NULL DEFAULT 'evidence_supported',
  status TEXT NOT NULL DEFAULT 'pending',
  clinician_note TEXT DEFAULT '',
  summary TEXT NOT NULL,
  uncertainty TEXT NOT NULL,
  reference_title TEXT DEFAULT '',
  reference_excerpt TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS follow_ups (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  item_type TEXT NOT NULL,
  text TEXT NOT NULL,
  due_date TEXT DEFAULT '',
  provenance TEXT NOT NULL DEFAULT 'ai_suggested',
  approved_by_clinician INTEGER NOT NULL DEFAULT 0,
  completed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS clinician_profiles (
  clinician_id TEXT PRIMARY KEY,
  user_id TEXT UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  full_name TEXT NOT NULL,
  specialty TEXT NOT NULL,
  registration_number TEXT DEFAULT '',
  facility TEXT DEFAULT '',
  contact_email TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS patient_clinician_assignments (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  clinician_id TEXT NOT NULL REFERENCES clinician_profiles(clinician_id) ON DELETE CASCADE,
  relationship_role TEXT NOT NULL DEFAULT 'Primary Reviewer',
  permission_scope TEXT NOT NULL DEFAULT 'read_review',
  status TEXT NOT NULL DEFAULT 'active',
  expires_at TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS caregiver_profiles (
  caregiver_id TEXT PRIMARY KEY,
  user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
  full_name TEXT NOT NULL,
  relationship TEXT NOT NULL,
  phone TEXT NOT NULL,
  email TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS caregiver_authorizations (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) on delete cascade,
  caregiver_id TEXT NOT NULL REFERENCES caregiver_profiles(caregiver_id) on delete cascade,
  permission_scope TEXT NOT NULL DEFAULT 'view_summary',
  status TEXT NOT NULL DEFAULT 'active',
  expires_at TEXT,
  granted_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS insurance_records (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  provider_name TEXT NOT NULL,
  plan_name TEXT DEFAULT '',
  masked_policy_number TEXT NOT NULL,
  policy_holder TEXT NOT NULL,
  coverage_type TEXT DEFAULT 'Individual/Family',
  valid_from TEXT DEFAULT '',
  valid_until TEXT DEFAULT '',
  emergency_helpline TEXT DEFAULT '',
  archived INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS appointments (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  clinician_id TEXT REFERENCES clinician_profiles(clinician_id) ON DELETE SET NULL,
  title TEXT NOT NULL,
  visit_mode TEXT NOT NULL DEFAULT 'In-Person',
  scheduled_at TEXT NOT NULL,
  location TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'Upcoming',
  notes TEXT DEFAULT '',
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS consent_records (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  consent_type TEXT NOT NULL,
  purpose TEXT NOT NULL,
  granted INTEGER NOT NULL DEFAULT 0,
  regulatory_basis TEXT DEFAULT 'India DPDP Act 2023 Explicit Consent',
  expires_at TEXT DEFAULT '',
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  category TEXT NOT NULL,
  target_route TEXT NOT NULL DEFAULT 'overview',
  read INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS activity_events (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  actor_name TEXT NOT NULL,
  actor_role TEXT NOT NULL,
  section TEXT NOT NULL,
  summary TEXT NOT NULL,
  provenance TEXT NOT NULL DEFAULT 'patient_provided',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS security_audit_logs (
  id text PRIMARY KEY,
  actor_id TEXT NOT NULL,
  actor_role TEXT NOT NULL,
  patient_id TEXT,
  action TEXT NOT NULL,
  resource_type TEXT NOT NULL,
  resource_id TEXT,
  outcome TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  patient_id TEXT REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
  id TEXT PRIMARY KEY,
  conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
  content TEXT NOT NULL,
  language TEXT DEFAULT 'en',
  provenance TEXT DEFAULT 'ai_suggested',
  citations_json TEXT DEFAULT '[]',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_memories (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  patient_id TEXT REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  category TEXT NOT NULL DEFAULT 'preference',
  memory TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'user_confirmed',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- ═══════════════════════════════════════════════════════════════════
-- PRESCRIPTION SCANNER & MEDICINE INTELLIGENCE (ADITYA Module)
-- ═══════════════════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS prescription_scans (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  document_id TEXT REFERENCES medical_documents(id) ON DELETE SET NULL,
  image_hash TEXT NOT NULL DEFAULT '',
  preprocessed_path TEXT DEFAULT '',
  quality_score REAL DEFAULT 0.0,
  quality_metrics_json TEXT DEFAULT '{}',
  doctor_name TEXT DEFAULT '',
  doctor_registration_no TEXT DEFAULT '',
  clinic_name TEXT DEFAULT '',
  prescription_date TEXT DEFAULT '',
  ocr_raw_text TEXT DEFAULT '',
  ocr_lines_json TEXT DEFAULT '[]',
  overall_confidence REAL DEFAULT 0.0,
  verification_status TEXT NOT NULL DEFAULT 'pending_review',
  verified_by_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
  verified_at TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prescription_scan_items (
  id TEXT PRIMARY KEY,
  scan_id TEXT NOT NULL REFERENCES prescription_scans(id) ON DELETE CASCADE,
  prescription_id TEXT REFERENCES prescriptions(id) ON DELETE SET NULL,
  ocr_raw_line TEXT NOT NULL DEFAULT '',
  source_line_ids_json TEXT DEFAULT '[]',
  uncertainty_bboxes_json TEXT DEFAULT '[]',
  drug_catalog_id TEXT DEFAULT '',
  brand_name TEXT DEFAULT '',
  generic_name TEXT DEFAULT '',
  strength TEXT DEFAULT '',
  formulation TEXT DEFAULT '',
  route TEXT DEFAULT '',
  prescribed_dose TEXT DEFAULT '',
  frequency_raw TEXT DEFAULT '',
  frequency_normalized TEXT DEFAULT '',
  timing TEXT DEFAULT '',
  duration TEXT DEFAULT '',
  special_instructions TEXT DEFAULT '',
  confidence_score REAL DEFAULT 0.0,
  confidence_breakdown_json TEXT DEFAULT '{}',
  verification_status TEXT NOT NULL DEFAULT 'pending_review',
  safety_flags_json TEXT DEFAULT '[]',
  source_references_json TEXT DEFAULT '[]',
  verified_explanation_json TEXT DEFAULT '{}',
  sort_order INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS medicine_catalog (
  id TEXT PRIMARY KEY,
  generic_name TEXT NOT NULL,
  brand_names_json TEXT DEFAULT '[]',
  strengths_json TEXT DEFAULT '[]',
  formulations_json TEXT DEFAULT '[]',
  routes_json TEXT DEFAULT '[]',
  drug_class TEXT DEFAULT '',
  plain_summary_en TEXT DEFAULT '',
  common_side_effects_json TEXT DEFAULT '[]',
  warnings_json TEXT DEFAULT '[]',
  source_reference TEXT DEFAULT 'synthetic_seed_data'
);

CREATE TABLE IF NOT EXISTS prescription_item_audits (
  id TEXT PRIMARY KEY,
  scan_id TEXT NOT NULL REFERENCES prescription_scans(id) ON DELETE CASCADE,
  item_id TEXT REFERENCES prescription_scan_items(id) ON DELETE CASCADE,
  actor_user_id TEXT NOT NULL,
  actor_role TEXT NOT NULL,
  action TEXT NOT NULL,
  field_name TEXT DEFAULT '',
  old_value TEXT DEFAULT '',
  new_value TEXT DEFAULT '',
  reason TEXT DEFAULT '',
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_prescription_scans_patient
  ON prescription_scans(patient_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_prescription_scan_items_scan
  ON prescription_scan_items(scan_id, sort_order);
CREATE INDEX IF NOT EXISTS idx_medicine_catalog_generic
  ON medicine_catalog(generic_name);
CREATE INDEX IF NOT EXISTS idx_prescription_item_audits_scan
  ON prescription_item_audits(scan_id, created_at DESC);

-- ═══════════════════════════════════════════════════════════════════
-- LABORATORY INTELLIGENCE (ADITYA Module)
-- ═══════════════════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS lab_report_scans (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  document_id TEXT REFERENCES medical_documents(id) ON DELETE SET NULL,
  image_hash TEXT NOT NULL DEFAULT '',
  file_path TEXT NOT NULL DEFAULT '',
  quality_score REAL DEFAULT 0.0,
  quality_metrics_json TEXT DEFAULT '{}',
  pages_processed INTEGER NOT NULL DEFAULT 1,
  results_count INTEGER NOT NULL DEFAULT 0,
  overall_confidence REAL DEFAULT 0.0,
  verification_status TEXT NOT NULL DEFAULT 'pending_review'
    CHECK (verification_status IN ('pending_review','clinician_verified','rejected','auto_verified')),
  verified_by_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
  verified_at TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lab_results (
  id TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id) ON DELETE CASCADE,
  scan_id TEXT NOT NULL REFERENCES lab_report_scans(id) ON DELETE CASCADE,
  source_document_id TEXT REFERENCES medical_documents(id) ON DELETE SET NULL,

  -- Original extracted text (never modified after extraction)
  original_ocr_text TEXT NOT NULL DEFAULT '',
  original_test_name TEXT NOT NULL DEFAULT '',
  original_value TEXT NOT NULL DEFAULT '',
  original_unit TEXT DEFAULT NULL,

  -- Normalized / structured
  normalized_test_name TEXT NOT NULL DEFAULT '',
  numeric_value REAL DEFAULT NULL,
  comparator TEXT DEFAULT NULL,          -- '<', '>', '<=', '>='

  -- Reference range (from OCR only — never guessed)
  reference_low REAL DEFAULT NULL,
  reference_high REAL DEFAULT NULL,
  reference_text TEXT DEFAULT NULL,

  -- Provenance
  collection_date TEXT DEFAULT NULL,
  lab_name TEXT DEFAULT NULL,
  source_line_id INTEGER NOT NULL DEFAULT 0,
  page_number INTEGER DEFAULT 1,

  -- OCR reliability
  ocr_confidence REAL NOT NULL DEFAULT 0.0,
  low_confidence INTEGER NOT NULL DEFAULT 0,

  -- Validation
  validation_status TEXT NOT NULL DEFAULT 'valid'
    CHECK (validation_status IN ('valid','invalid','uncertain')),
  validation_notes_json TEXT DEFAULT '[]',

  -- Clinical flags
  abnormality_status TEXT NOT NULL DEFAULT 'unknown'
    CHECK (abnormality_status IN ('normal','low','high','unknown','uncertain')),
  is_abnormal INTEGER NOT NULL DEFAULT 0,

  -- Review
  review_needed INTEGER NOT NULL DEFAULT 0,
  review_reasons_json TEXT DEFAULT '[]',
  clinician_note TEXT DEFAULT '',
  verified_by_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
  verified_at TEXT DEFAULT '',

  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lab_result_audits (
  id TEXT PRIMARY KEY,
  scan_id TEXT NOT NULL REFERENCES lab_report_scans(id) ON DELETE CASCADE,
  result_id TEXT REFERENCES lab_results(id) ON DELETE CASCADE,
  actor_user_id TEXT NOT NULL,
  actor_role TEXT NOT NULL,
  action TEXT NOT NULL,
  field_name TEXT DEFAULT '',
  old_value TEXT DEFAULT '',
  new_value TEXT DEFAULT '',
  reason TEXT DEFAULT '',
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_lab_report_scans_patient
  ON lab_report_scans(patient_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_lab_results_patient_name
  ON lab_results(patient_id, normalized_test_name, collection_date DESC);
CREATE INDEX IF NOT EXISTS idx_lab_results_scan
  ON lab_results(scan_id, source_line_id);
CREATE INDEX IF NOT EXISTS idx_lab_result_audits_scan
  ON lab_result_audits(scan_id, created_at DESC);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class SubRosaSQLiteDB:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        self._init_schema_and_seed()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema_and_seed(self) -> None:
        with self.connect() as conn:
            conn.executescript(SQLITE_SCHEMA)
            count = conn.execute("SELECT COUNT(*) FROM patient_profiles").fetchone()[0]
            if count == 0:
                self._seed_demo_data(conn)
            self._seed_medicine_catalog(conn)

    def _seed_medicine_catalog(self, conn: sqlite3.Connection) -> None:
        catalog_path = ROOT_DIR / "backend" / "app" / "data" / "synthetic_medicine_catalog.json"
        if not catalog_path.exists():
            return
        with open(catalog_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for med in data.get("medicines", []):
            conn.execute(
                """INSERT OR IGNORE INTO medicine_catalog
                   (id, generic_name, brand_names_json, strengths_json,
                    formulations_json, routes_json, drug_class,
                    plain_summary_en, common_side_effects_json, warnings_json,
                    source_reference)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    med["id"],
                    med["generic_name"],
                    json.dumps(med.get("brand_names", [])),
                    json.dumps(med.get("strengths", [])),
                    json.dumps(med.get("formulations", [])),
                    json.dumps(med.get("routes", [])),
                    med.get("drug_class", ""),
                    med.get("plain_summary_en", ""),
                    json.dumps(med.get("common_side_effects", [])),
                    json.dumps(med.get("warnings", [])),
                    "synthetic_seed_data",
                ),
            )

    def reset(self) -> None:
        if self.db_path.exists():
            self.db_path.unlink()
        self._init_schema_and_seed()

    def _seed_demo_data(self, conn: sqlite3.Connection) -> None:
        import hashlib
        import secrets

        salt = secrets.token_hex(8)
        dk = hashlib.pbkdf2_hmac("sha256", b"demo123", salt.encode("utf-8"), 120000)
        pw_hash = f"pbkdf2${salt}${dk.hex()}"

        ts = now_iso()
        future_expiry = (datetime.now(timezone.utc) + timedelta(days=90)).strftime("%Y-%m-%dT%H:%M:%SZ")

        users = [
            ("DEMO-PT-042", "demo.patient@subrosa.example", pw_hash, "patient", "Aarav Sharma (Demo)", 0, "none", "active", ts, ts),
            ("DEMO-DR-09", "dr.rao@subrosa.example", pw_hash, "clinician", "Dr. Kavita Rao (Demo)", 1, "authenticator_app", "active", ts, ts),
            ("DEMO-CG-01", "caregiver.meera@subrosa.example", pw_hash, "caregiver", "Meera Sharma (Demo)", 0, "none", "active", ts, ts),
            ("DEMO-ADM-01", "admin@subrosa.example", pw_hash, "admin", "System Security Admin (Demo)", 1, "authenticator_app", "active", ts, ts),
        ]
        conn.executemany(
            "INSERT INTO users VALUES (?,?,?,?,?,?,?,?,?,?)",
            users,
        )

        for uid, *_ in users:
            conn.execute(
                "INSERT INTO user_preferences VALUES (?,?,?,?,?,?,?,?,?,?)",
                (uid, "en", "in_app", 0, 0, "standard", 1, 1, 1, ts),
            )
            conn.execute(
                "INSERT INTO authentication_sessions VALUES (?,?,?,?,?,?,?)",
                (f"sess-{uid.lower()}", uid, "Web Browser Session (Demo)", "127.0.0.1", 0, future_expiry, "2020-01-01T00:00:00Z"),
            )

        def ins(table: str, vals: tuple) -> None:
            placeholders = ",".join("?" for _ in vals)
            conn.execute(f"INSERT INTO {table} VALUES ({placeholders})", vals)

        ins("patient_profiles", (
            "PT-SR-0042", "DEMO-PT-042", "Aarav Sharma (Demo)", "Aarav", "1982-04-14", 44,
            "Male", "Male", "O+", "Married", "Indian", "English", "active",
            "partially_verified", "2026-11-01T09:00:00Z", ts,
        ))
        ins("patient_identifiers", ("id-1", "PT-SR-0042", "SUB ROSA MRN", "SR-****-0042", "SUB ROSA Hub", 1, ts))
        ins("patient_identifiers", ("id-2", "PT-SR-0042", "ABHA Health ID (Demo)", "91-****-****-4201", "ABDM Sandbox (Demo)", 0, ts))
        ins("patient_contacts", ("cnt-1", "PT-SR-0042", "+91-90000-00042", "+91-90000-00049", "demo.patient@subrosa.example", "Phone & In-App", ts))
        ins("patient_addresses", ("addr-1", "PT-SR-0042", "Home", "42-18 MVP Colony", "Near Health Park", "Visakhapatnam", "Andhra Pradesh", "530017", "India", 1, ts))
        ins("emergency_contacts", ("ec-1", "PT-SR-0042", "Meera Sharma (Demo)", "Spouse", "+91-90000-00043", "", "caregiver.meera@subrosa.example", 1, 1, "Primary emergency point of contact.", 0, ts))

        ins("medical_histories", ("mh-1", "PT-SR-0042", "Childhood seasonal asthma; no prior ICU admissions; recent 3-week fatigue.", "Standard medical care", "Not specified", "Independent", "2019: Day-care septoplasty (uncomplicated)", "patient_provided", 0, ts))
        ins("allergies", ("alg-1", "PT-SR-0042", "Penicillin", "Medication", "Maculopapular skin rash", "Moderate", "2015-03-10", "Active", "clinician_confirmed", 1, ts))
        ins("conditions", ("cnd-1", "PT-SR-0042", "Mild Intermittent Bronchial Asthma", "J45.20", "2020-08-01", "Chronic", "Mild", "Controlled with PRN inhaler.", "clinician_confirmed", 1, ts))
        ins("conditions", ("cnd-2", "PT-SR-0042", "Suspected Iron-Deficiency Anemia (Under Evaluation)", "", "2026-11-21", "Active", "Moderate", "Pending serum ferritin & MCV review.", "extracted", 0, ts))
        ins("medications", ("med-1", "PT-SR-0042", "Ferrous Ascorbate + Folic Acid", "100 mg / 1.5 mg", "Oral", "Once daily after lunch", "2026-11-18", "", "Dr. Kavita Rao (Demo)", "Active", "extracted", 0, ts))
        ins("medications", ("med-2", "PT-SR-0042", "Salbutamol HFA Inhaler", "100 mcg (1-2 puffs)", "Inhalation", "PRN wheeze", "2025-09-10", "", "Dr. Kavita Rao (Demo)", "Active", "clinician_confirmed", 1, ts))
        ins("prescriptions", ("rx-1", "PT-SR-0042", "doc-2", "Ferrous Ascorbate + Folic Acid", "100 mg / 1.5 mg (1 tab)", "Once daily", "30 days", 0, 1, 0, 0, "Take once daily after lunch with water. Avoid tea/coffee within 1 hour.", 0, "extracted", ts))
        ins("prescriptions", ("rx-2", "PT-SR-0042", "doc-2", "Salbutamol HFA Inhaler", "100 mcg (1–2 puffs)", "PRN", "Ongoing", 0, 0, 0, 1, "As needed for wheeze or chest tightness; rinse mouth if advised.", 1, "clinician_confirmed", ts))
        ins("procedures", ("proc-1", "PT-SR-0042", "Nasal Septoplasty", "2019-06-18", "Care City Hospital (Demo)", "Dr. S. Verma (Demo)", "Deviated nasal septum", "Uncomplicated recovery.", "patient_provided", 0, 0, ts))
        ins("family_histories", ("fam-1", "PT-SR-0042", "Father", "Type 2 Diabetes Mellitus", 52, "Living", "Managed on oral therapy.", "patient_provided", 0, ts))
        ins("lifestyle_records", ("life-1", "PT-SR-0042", "Never", "Occasional (social)", "Moderate (3x/week walking)", "Mixed balanced diet", 6.8, "Software / Desk-based", "Reports daytime fatigue for 3 weeks.", ts))
        ins("vital_measurements", ("vit-1", "PT-SR-0042", "2026-11-24T08:30:00Z", 174.0, 72.5, 23.9, 122, 78, 72, 98, 36.7, 16, "validated_device", "Clinical Oximeter", "High", "Baseline morning clinic check (Demo)"))
        ins("vital_measurements", ("vit-2", "PT-SR-0042", "2026-11-24T08:35:00Z", None, None, None, None, None, 72, None, None, None, "rppg_estimate", "Good (0.89)", "Prototype Estimate", "Contactless camera check matched reference."))
        ins("immunizations", ("imm-1", "PT-SR-0042", "Tetanus Toxoid (Tdap Booster)", "Booster", "2023-02-14", "2033-02-14", "MVGR Health Center (Demo)", "LOT-DEMO-23", 1, 0, ts))

        ins("medical_documents", ("doc-1", "PT-SR-0042", "CBC_Lipid_Panel_Nov2026_DEMO.pdf", "Lab Report", None, "application/pdf", 428100, "processed", 1, "extracted", "2026-11-21"))
        ins("document_extractions", ("ext-1", "doc-1", "PT-SR-0042", "demo-seed", "Hemoglobin: 11.4 g/dL | Fasting Glucose: 108 mg/dL | Total Cholesterol: 212 mg/dL", "Hb 11.4 g/dL (below lab ref); Total Cholesterol 212 mg/dL; Fasting Glucose 108 mg/dL.", "Prior baseline CBC (>6 months ago) not attached.", json.dumps([{"key": "Hemoglobin", "value": "11.4 g/dL", "flag": "Attention"}, {"key": "Fasting Glucose", "value": "108 mg/dL", "flag": "Borderline"}]), 0, ts))
        ins("medical_documents", ("doc-2", "PT-SR-0042", "Outpatient_Rx_Oct2026_DEMO.png", "Prescription", None, "image/png", 892400, "processed", 1, "extracted", "2026-11-18"))
        ins("document_extractions", ("ext-2", "doc-2", "PT-SR-0042", "demo-seed", "Ferrous Ascorbate + Folic Acid 1 tab OD; Salbutamol HFA PRN", "Extracted oral iron supplement and rescue inhaler.", "Prescriber stamp partly cropped.", json.dumps([{"key": "Ferrous Ascorbate", "value": "1 tab OD", "flag": "Active"}]), 0, ts))

        ins("symptoms_entries", ("sym-1", "PT-SR-0042", "2026-11-22", "Persistent fatigue & mild exertional breathlessness", "3 weeks", "Moderate", "Noticed while climbing two flights of stairs; improves with rest.", "patient_provided", "Active"))
        ins("risk_observations", ("obs-1", "PT-SR-0042", "doc-1", "Combined Fatigue + Low Hemoglobin Pattern Requiring Clinical Evaluation", "review_priority", "evidence_supported", "pending", "", "Self-reported 3-week fatigue aligns with extracted Hb 11.4 g/dL on the November lab sheet.", "No prior baseline ferritin, MCV, or reticulocyte panel is uploaded.", "Demo Reference: Primary Care Anemia Evaluation Guidance", "Clinical evaluation typically considers CBC indices (MCV), iron studies (ferritin), and medication review."))
        ins("follow_ups", ("fu-1", "PT-SR-0042", "Clinic Question", "Confirm whether serum ferritin, vitamin B12, and MCV indices should be ordered.", "2026-12-01", "ai_suggested", 0, 0))

        ins("clinician_profiles", ("CLN-DR-09", "DEMO-DR-09", "Dr. Kavita Rao (Demo)", "Internal Medicine", "APMC-DEMO-4921", "SUB ROSA Partner Clinic", "dr.rao@subrosa.example"))
        ins("patient_clinician_assignments", ("asg-1", "PT-SR-0042", "CLN-DR-09", "Primary Reviewer", "read_review_verify", "active", future_expiry, ts))
        ins("caregiver_profiles", ("CG-01", "DEMO-CG-01", "Meera Sharma (Demo)", "Spouse", "+91-90000-00043", "caregiver.meera@subrosa.example"))
        ins("caregiver_authorizations", ("cga-1", "PT-SR-0042", "CG-01", "view_summary", "active", future_expiry, ts))
        ins("insurance_records", ("ins-1", "PT-SR-0042", "National Health Shield (Demo)", "Family Floater Gold", "NHS-****-8821", "Aarav Sharma (Demo)", "Family Floater", "2026-01-01", "2027-01-01", "1800-000-0000", 0, ts))
        ins("appointments", ("apt-1", "PT-SR-0042", "CLN-DR-09", "CBC & Fatigue Follow-up Consultation", "In-Person", "2026-12-02T10:30:00Z", "SUB ROSA Partner Clinic Room 4", "Upcoming", "Carry Nov CBC PDF and recent vitals.", ts))

        for c_row in [
            ("con-1", "PT-SR-0042", "Care-Team Clinical Sharing", "Allow assigned clinicians to view records and verify observations.", 1, "India DPDP Act 2023 Explicit Consent", future_expiry, ts),
            ("con-2", "PT-SR-0042", "Automated Document Extraction (OCR/Parsing)", "Allow machine parsing of uploaded PDFs/images into structured draft fields.", 1, "India DPDP Act 2023 Explicit Consent", future_expiry, ts),
            ("con-3", "PT-SR-0042", "Camera-Based rPPG Estimation", "Process facial skin colour frames locally in browser memory (never uploaded).", 1, "India DPDP Act 2023 Explicit Consent", future_expiry, ts),
            ("con-4", "PT-SR-0042", "Discharge & Follow-up SMS Reminders", "Allow care-team-approved SMS reminders for upcoming clinic visits.", 0, "India DPDP Act 2023 Explicit Consent", "", ts),
        ]:
            ins("consent_records", c_row)

        ins("notifications", ("notif-1", "PT-SR-0042", "Clinician pre-visit review pending", "1 observation flag awaits clinician verification.", "Review", "early-risk", 0, ts))
        ins("activity_events", ("act-1", "PT-SR-0042", "Aarav Sharma (Demo)", "patient", "Identity & Profile", "Initialized unified Patient Profile record.", "patient_provided", ts))
        ins("security_audit_logs", ("aud-1", "DEMO-PT-042", "patient", "PT-SR-0042", "seed_workspace", "patient_profiles", "PT-SR-0042", "allowed", ts))
        ins("conversations", ("conv-demo-1", "DEMO-PT-042", "PT-SR-0042", "CBC & Iron Follow-up Discussion (Demo)", ts, ts))
        ins("messages", (
            "msg-demo-1",
            "conv-demo-1",
            "assistant",
            "Hello! I am the SUB ROSA Multilingual Voice & Text Assistant. I can explain your uploaded reports with source citations and prepare questions for your clinician, but I cannot diagnose or prescribe.",
            "en",
            "ai_suggested",
            "[]",
            ts,
        ))
        ins("user_memories", ("mem-1", "DEMO-PT-042", "PT-SR-0042", "language_preference", "Prefers plain-language explanations with simple definitions.", "user_confirmed", ts, ts))
        ins("user_memories", ("mem-2", "DEMO-PT-042", "PT-SR-0042", "clinical_context", "Follows up with Dr. Kavita Rao for mild asthma and recent fatigue.", "user_confirmed", ts, ts))


sqlite_db = SubRosaSQLiteDB()
