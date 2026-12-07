-- SUB ROSA Strict Row-Level Security (RLS) Policies (Supabase / PostgreSQL)
-- Enforces patient ownership, active non-expired clinician assignment, and caregiver authorization.

do $$
declare
  tbl text;
begin
  foreach tbl in array array[
    'users','authentication_sessions','user_preferences','patient_profiles',
    'patient_identifiers','patient_contacts','patient_addresses','emergency_contacts',
    'medical_histories','allergies','conditions','medications','prescriptions',
    'procedures','family_histories','lifestyle_records','vital_measurements',
    'immunizations','medical_documents','document_extractions','clinician_profiles',
    'patient_clinician_assignments','caregiver_profiles','caregiver_authorizations',
    'insurance_records','appointments','consent_records','notifications',
    'activity_events','security_audit_logs'
  ] loop
    execute format('alter table public.%I enable row level security;', tbl);
  end loop;
end $$;

-- Helper predicate: active non-expired clinician assignment
create or replace function public.is_authorized_clinician(target_patient_id text)
returns boolean language sql stable as $$
  select exists (
    select 1
    from public.patient_clinician_assignments a
    join public.clinician_profiles c on c.clinician_id = a.clinician_id
    where a.patient_id = target_patient_id
      and c.user_id = auth.uid()::text
      and a.status = 'active'
      and (a.expires_at is null or a.expires_at > now())
  );
$$;

-- Helper predicate: active non-expired caregiver authorization
create or replace function public.is_authorized_caregiver(target_patient_id text)
returns boolean language sql stable as $$
  select exists (
    select 1
    from public.caregiver_authorizations ca
    join public.caregiver_profiles cg on cg.caregiver_id = ca.caregiver_id
    where ca.patient_id = target_patient_id
      and cg.user_id = auth.uid()::text
      and ca.status = 'active'
      and (ca.expires_at is null or ca.expires_at > now())
  );
$$;

-- Helper predicate: patient owns this patient_id
create or replace function public.is_patient_owner(target_patient_id text)
returns boolean language sql stable as $$
  select exists (
    select 1 from public.patient_profiles p
    where p.patient_id = target_patient_id and p.user_id = auth.uid()::text
  );
$$;

create policy "users_self" on public.users for select using (id = auth.uid()::text);
create policy "prefs_self" on public.user_preferences for all using (user_id = auth.uid()::text);
create policy "sessions_self" on public.authentication_sessions for all using (user_id = auth.uid()::text);

create policy "patient_profile_read" on public.patient_profiles
  for select using (
    user_id = auth.uid()::text
    or public.is_authorized_clinician(patient_id)
    or public.is_authorized_caregiver(patient_id)
  );

create policy "patient_profile_owner_update" on public.patient_profiles
  for update using (user_id = auth.uid()::text);

-- Patient-scoped clinical tables (read for owner / authorized clinician / caregiver; write for owner / clinician)
create policy "allergies_access" on public.allergies
  for select using (public.is_patient_owner(patient_id) or public.is_authorized_clinician(patient_id) or public.is_authorized_caregiver(patient_id));
create policy "allergies_write" on public.allergies
  for all using (public.is_patient_owner(patient_id) or public.is_authorized_clinician(patient_id));

create policy "conditions_access" on public.conditions
  for select using (public.is_patient_owner(patient_id) or public.is_authorized_clinician(patient_id) or public.is_authorized_caregiver(patient_id));
create policy "conditions_write" on public.conditions
  for all using (public.is_patient_owner(patient_id) or public.is_authorized_clinician(patient_id));

create policy "vitals_access" on public.vital_measurements
  for select using (public.is_patient_owner(patient_id) or public.is_authorized_clinician(patient_id) or public.is_authorized_caregiver(patient_id));
create policy "vitals_write" on public.vital_measurements
  for all using (public.is_patient_owner(patient_id) or public.is_authorized_clinician(patient_id));

create policy "documents_access" on public.medical_documents
  for select using (public.is_patient_owner(patient_id) or public.is_authorized_clinician(patient_id));
create policy "documents_write" on public.medical_documents
  for all using (public.is_patient_owner(patient_id));

create policy "consents_owner_only" on public.consent_records
  for all using (public.is_patient_owner(patient_id));

create policy "audit_logs_read_admin_or_owner" on public.security_audit_logs
  for select using (
    actor_id = auth.uid()::text
    or exists (select 1 from public.users u where u.id = auth.uid()::text and u.role = 'admin')
  );
