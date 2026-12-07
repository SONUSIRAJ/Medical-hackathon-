-- SUB ROSA Complete Normalized Healthcare Database Schema (PostgreSQL / Supabase)
-- Single unified patient_id across all clinical, document, rPPG, and profile modules.

create extension if not exists "pgcrypto";

-- 1. Core Users & Preferences
create table if not exists public.users (
  id text primary key,
  email text unique not null,
  password_hash text not null,
  role text not null check (role in ('patient', 'clinician', 'caregiver', 'admin')) default 'patient',
  full_name text not null,
  two_factor_enabled boolean not null default false,
  two_factor_method text default 'none',
  account_status text not null check (account_status in ('active', 'locked', 'deactivated')) default 'active',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.authentication_sessions (
  id text primary key,
  user_id text not null references public.users(id) on delete cascade,
  device_label text not null,
  ip_hint text,
  revoked boolean not null default false,
  expires_at timestamptz not null,
  created_at timestamptz not null default now()
);

create table if not exists public.user_preferences (
  user_id text primary key references public.users(id) on delete cascade,
  preferred_language text not null default 'en',
  communication_channel text not null default 'in_app',
  compact_density boolean not null default false,
  high_contrast boolean not null default false,
  font_scale text not null default 'standard',
  notify_documents boolean not null default true,
  notify_reviews boolean not null default true,
  notify_followups boolean not null default true,
  updated_at timestamptz not null default now()
);

-- 2. Patient Identity, Identifiers, Contacts & Emergency Contacts
create table if not exists public.patient_profiles (
  patient_id text primary key,
  user_id text unique not null references public.users(id) on delete cascade,
  full_name text not null,
  preferred_name text,
  date_of_birth date,
  age int check (age between 0 and 125),
  sex_at_birth text check (sex_at_birth in ('Male', 'Female', 'Intersex', 'Prefer not to say')),
  gender_identity text,
  blood_group text,
  marital_status text,
  nationality text default 'Indian',
  primary_language text not null default 'English',
  profile_status text not null check (profile_status in ('active', 'incomplete', 'archived')) default 'active',
  verification_status text not null check (verification_status in ('unverified', 'partially_verified', 'clinician_verified')) default 'unverified',
  registered_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.patient_identifiers (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  id_type text not null, -- e.g. MRN, ABHA, National_ID
  masked_value text not null,
  issuing_authority text,
  verified boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists public.patient_contacts (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  primary_phone text not null,
  secondary_phone text,
  email text not null,
  preferred_channel text not null default 'phone',
  updated_at timestamptz not null default now()
);

create table if not exists public.patient_addresses (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  address_type text not null default 'Home',
  line1 text not null,
  line2 text,
  city text not null,
  state text not null,
  postal_code text not null,
  country text not null default 'India',
  is_primary boolean not null default true,
  updated_at timestamptz not null default now()
);

create table if not exists public.emergency_contacts (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  contact_name text not null,
  relationship text not null,
  primary_phone text not null,
  alternate_phone text,
  email text,
  priority_order int not null default 1,
  can_receive_alerts boolean not null default true,
  notes text,
  archived boolean not null default false,
  updated_at timestamptz not null default now()
);

-- 3. Clinical Background, Allergies, Conditions, Medications, Procedures, Family, Lifestyle, Vitals, Immunizations
create table if not exists public.medical_histories (
  id text primary key,
  patient_id text unique not null references public.patient_profiles(patient_id) on delete cascade,
  summary_notes text,
  blood_transfusion_pref text default 'Standard medical care',
  organ_donor_status text default 'Not specified',
  mobility_status text default 'Independent',
  hospitalization_history text,
  source text not null default 'patient_provided',
  verified_by_clinician boolean not null default false,
  updated_at timestamptz not null default now()
);

create table if not exists public.allergies (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  allergen text not null,
  category text not null check (category in ('Medication', 'Food', 'Environmental', 'Contrast/Latex', 'Other')),
  reaction text not null,
  severity text not null check (severity in ('Mild', 'Moderate', 'Severe', 'Life-Threatening')),
  onset_date date,
  status text not null check (status in ('Active', 'Resolved', 'Archived')) default 'Active',
  source text not null default 'patient_provided',
  verified_by_clinician boolean not null default false,
  updated_at timestamptz not null default now()
);

create table if not exists public.conditions (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  condition_name text not null,
  clinical_code text,
  onset_date date,
  clinical_status text not null check (clinical_status in ('Active', 'Chronic', 'In Remission', 'Resolved', 'Archived')) default 'Active',
  severity text not null default 'Moderate',
  notes text,
  source text not null default 'patient_provided',
  verified_by_clinician boolean not null default false,
  updated_at timestamptz not null default now()
);

create table if not exists public.medications (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  medication_name text not null,
  dosage text not null,
  route text not null default 'Oral',
  frequency text not null,
  start_date date,
  end_date date,
  prescriber text,
  status text not null check (status in ('Active', 'Completed', 'Paused', 'Archived')) default 'Active',
  source text not null default 'patient_provided',
  verified_by_clinician boolean not null default false,
  updated_at timestamptz not null default now()
);

create table if not exists public.prescriptions (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  source_doc_id text,
  medication text not null,
  dosage text not null,
  frequency text not null,
  duration text,
  morning boolean not null default false,
  afternoon boolean not null default false,
  night boolean not null default false,
  prn boolean not null default false,
  instruction text not null,
  verified_by_clinician boolean not null default false,
  provenance text not null check (provenance in ('patient_provided', 'extracted', 'clinician_confirmed')),
  updated_at timestamptz not null default now()
);

create table if not exists public.procedures (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  procedure_name text not null,
  procedure_date date,
  facility text,
  clinician_name text,
  indication text,
  outcome_notes text,
  source text not null default 'patient_provided',
  verified_by_clinician boolean not null default false,
  archived boolean not null default false,
  updated_at timestamptz not null default now()
);

create table if not exists public.family_histories (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  relationship text not null,
  condition_name text not null,
  age_at_diagnosis int,
  living_status text default 'Living',
  notes text,
  source text not null default 'patient_provided',
  archived boolean not null default false,
  updated_at timestamptz not null default now()
);

create table if not exists public.lifestyle_records (
  id text primary key,
  patient_id text unique not null references public.patient_profiles(patient_id) on delete cascade,
  tobacco_use text not null default 'Never',
  alcohol_use text not null default 'None',
  physical_activity text not null default 'Moderate',
  diet_pattern text not null default 'Balanced',
  sleep_hours_avg numeric(3,1) default 7.0,
  occupation_exposures text,
  notes text,
  updated_at timestamptz not null default now()
);

create table if not exists public.vital_measurements (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  measured_at timestamptz not null default now(),
  height_cm numeric(5,1),
  weight_kg numeric(5,1),
  bmi numeric(4,1),
  bp_systolic int,
  bp_diastolic int,
  pulse_bpm int,
  spo2_pct int,
  temp_c numeric(4,1),
  resp_rate int,
  device_source text not null default 'manual_entry', -- validated_device | rppg_estimate | manual_entry
  signal_quality text,
  confidence_level text,
  notes text
);

create table if not exists public.immunizations (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  vaccine_name text not null,
  dose_number text,
  administered_date date,
  next_due_date date,
  provider_facility text,
  lot_number text,
  verified_by_clinician boolean not null default false,
  archived boolean not null default false,
  updated_at timestamptz not null default now()
);

-- 4. Documents, Extractions & Risk Review
create table if not exists public.medical_documents (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  file_name text not null,
  category text not null,
  storage_object_path text,
  mime_type text,
  size_bytes bigint not null default 0,
  processing_status text not null check (processing_status in ('uploaded', 'processed', 'needs_retry', 'archived')),
  version int not null default 1,
  provenance text not null default 'extracted',
  uploaded_at timestamptz not null default now()
);

create table if not exists public.document_extractions (
  id text primary key,
  document_id text not null references public.medical_documents(id) on delete cascade,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  ocr_engine text,
  extracted_text text,
  summary text,
  missing_info_note text,
  extracted_fields_json text,
  verified_by_clinician boolean not null default false,
  created_at timestamptz not null default now()
);

-- 5. Care Team, Clinicians, Caregivers, Insurance, Appointments
create table if not exists public.clinician_profiles (
  clinician_id text primary key,
  user_id text unique not null references public.users(id) on delete cascade,
  full_name text not null,
  specialty text not null,
  registration_number text,
  facility text,
  contact_email text not null
);

create table if not exists public.patient_clinician_assignments (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  clinician_id text not null references public.clinician_profiles(clinician_id) on delete cascade,
  relationship_role text not null default 'Primary Reviewer',
  permission_scope text not null default 'read_review',
  status text not null check (status in ('active', 'revoked', 'expired')) default 'active',
  expires_at timestamptz,
  created_at timestamptz not null default now()
);

create table if not exists public.caregiver_profiles (
  caregiver_id text primary key,
  user_id text references public.users(id) on delete set null,
  full_name text not null,
  relationship text not null,
  phone text not null,
  email text
);

create table if not exists public.caregiver_authorizations (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  caregiver_id text not null references public.caregiver_profiles(caregiver_id) on delete cascade,
  permission_scope text not null check (permission_scope in ('view_summary', 'upload_documents', 'full_assist')) default 'view_summary',
  status text not null check (status in ('active', 'revoked', 'expired')) default 'active',
  expires_at timestamptz,
  granted_at timestamptz not null default now()
);

create table if not exists public.insurance_records (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  provider_name text not null,
  plan_name text,
  masked_policy_number text not null,
  policy_holder text not null,
  coverage_type text default 'Individual/Family',
  valid_from date,
  valid_until date,
  emergency_helpline text,
  archived boolean not null default false,
  updated_at timestamptz not null default now()
);

create table if not exists public.appointments (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  clinician_id text references public.clinician_profiles(clinician_id) on delete set null,
  title text not null,
  visit_mode text not null check (visit_mode in ('In-Person', 'Telehealth', 'Lab Visit')) default 'In-Person',
  scheduled_at timestamptz not null,
  location text,
  status text not null check (status in ('Upcoming', 'Completed', 'Cancelled')) default 'Upcoming',
  notes text,
  updated_at timestamptz not null default now()
);

-- 6. Consent, Notifications, Activity & Security Audit Logs
create table if not exists public.consent_records (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  consent_type text not null,
  purpose text not null,
  granted boolean not null default false,
  regulatory_basis text default 'India DPDP Act 2023 Explicit Consent',
  expires_at timestamptz,
  updated_at timestamptz not null default now()
);

create table if not exists public.notifications (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  title text not null,
  body text not null,
  category text not null,
  target_route text not null default 'overview',
  read boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists public.activity_events (
  id text primary key,
  patient_id text not null references public.patient_profiles(patient_id) on delete cascade,
  actor_name text not null,
  actor_role text not null,
  section text not null,
  summary text not null,
  provenance text not null default 'patient_provided',
  created_at timestamptz not null default now()
);

create table if not exists public.security_audit_logs (
  id text primary key,
  actor_id text not null,
  actor_role text not null,
  patient_id text,
  action text not null,
  resource_type text not null,
  resource_id text,
  outcome text not null check (outcome in ('allowed', 'denied', 'error')),
  created_at timestamptz not null default now()
);

-- Indexes for fast patient-scoped lookups
create index if not exists idx_allergies_patient on public.allergies(patient_id);
create index if not exists idx_conditions_patient on public.conditions(patient_id);
create index if not exists idx_meds_patient on public.medications(patient_id);
create index if not exists idx_vitals_patient on public.vital_measurements(patient_id, measured_at desc);
create index if not exists idx_docs_patient on public.medical_documents(patient_id);
create index if not exists idx_assignments_clinician on public.patient_clinician_assignments(clinician_id, status);
create index if not exists idx_caregiver_auth_patient on public.caregiver_authorizations(patient_id, status);
create index if not exists idx_audit_patient on public.security_audit_logs(patient_id, created_at desc);

-- 7. AI Assistant Long-Term Memory & Conversation History (Separate Systems)
create table if not exists public.conversations (
  id text primary key,
  user_id text not null references public.users(id) on delete cascade,
  patient_id text references public.patient_profiles(patient_id) on delete cascade,
  title text not null default 'New Health Conversation',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.messages (
  id text primary key,
  conversation_id text not null references public.conversations(id) on delete cascade,
  role text not null check (role in ('user', 'assistant', 'system')),
  content text not null,
  language text default 'en',
  provenance text default 'ai_suggested',
  citations_json text default '[]',
  created_at timestamptz not null default now()
);

create table if not exists public.user_memories (
  id text primary key,
  user_id text not null references public.users(id) on delete cascade,
  patient_id text references public.patient_profiles(patient_id) on delete cascade,
  category text not null default 'preference',
  memory text not null,
  source text not null default 'user_confirmed',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
