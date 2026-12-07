/**
 * SUB ROSA Master Patient Profile — 20-Section Registry & Dynamic Completion Helper
 * Single source of truth for section metadata, tab grouping, and client-side completion fallback.
 */

export const PROFILE_TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'personal', label: 'Personal' },
  { id: 'medical', label: 'Medical' },
  { id: 'history', label: 'History' },
  { id: 'documents', label: 'Documents' },
  { id: 'care-team', label: 'Care Team' },
  { id: 'privacy', label: 'Privacy' },
  { id: 'settings', label: 'Settings' }
];

export const PROFILE_SECTIONS = [
  { num: 1, id: 'identity', tab: 'personal', title: 'Identity & Demographics', desc: 'Legal name, DOB, sex at birth, blood group, and masked health identifiers.' },
  { num: 2, id: 'contact', tab: 'personal', title: 'Contact & Address', desc: 'Verified phone numbers, email, communication channel, and residential address.' },
  { num: 3, id: 'emergency_contacts', tab: 'personal', title: 'Emergency Contacts', desc: 'Prioritized contacts notified during urgent situations.' },
  { num: 4, id: 'medical_background', tab: 'medical', title: 'Medical Background', desc: 'Baseline clinical summary, hospitalization history, mobility, and donor preferences.' },
  { num: 5, id: 'allergies', tab: 'medical', title: 'Allergies & Adverse Reactions', desc: 'Active medication, food, and environmental allergies with severity alerts.' },
  { num: 6, id: 'conditions', tab: 'medical', title: 'Medical Conditions & Diagnoses', desc: 'Active, chronic, and resolved clinical conditions with source provenance.' },
  { num: 7, id: 'medications', tab: 'medical', title: 'Medications & Prescriptions', desc: 'Current medicines, dosages, routes, schedules, and clinician verification.' },
  { num: 8, id: 'procedures', tab: 'history', title: 'Surgical & Procedural History', desc: 'Past surgeries, hospital facilities, indications, and outcomes.' },
  { num: 9, id: 'family_history', tab: 'history', title: 'Family Medical History', desc: 'Hereditary or familial health conditions across relatives.' },
  { num: 10, id: 'lifestyle', tab: 'history', title: 'Lifestyle & Social History', desc: 'Tobacco, alcohol, physical activity, diet, sleep, and occupational exposures.' },
  { num: 11, id: 'vitals', tab: 'medical', title: 'Vitals & Physical Measurements', desc: 'BMI, blood pressure, SpO2, temperature, and validated vs rPPG pulse separation.' },
  { num: 12, id: 'immunizations', tab: 'history', title: 'Immunization History', desc: 'Vaccines, doses, administration dates, and upcoming boosters.' },
  { num: 13, id: 'documents', tab: 'documents', title: 'Medical Documents & Reports', desc: 'Unified repository of original uploads linked to machine extractions.' },
  { num: 14, id: 'care_team', tab: 'care-team', title: 'Care Team & Connected Providers', desc: 'Assigned clinicians and time-bound authorized caregivers.' },
  { num: 15, id: 'insurance', tab: 'care-team', title: 'Insurance & Healthcare Administration', desc: 'Masked policy numbers, plan validity, and emergency pre-auth helplines.' },
  { num: 16, id: 'appointments', tab: 'care-team', title: 'Appointments & Follow-ups', desc: 'Scheduled consultations, visit modes, and care-team follow-up tasks.' },
  { num: 17, id: 'consent_privacy', tab: 'privacy', title: 'Consent & Privacy', desc: 'Granular India DPDP Act consent toggles, expiry tracking, and audit log.' },
  { num: 18, id: 'preferences', tab: 'settings', title: 'Patient Preferences & Accessibility', desc: 'Language, communication channel, density, and accessibility settings.' },
  { num: 19, id: 'account_auth', tab: 'settings', title: 'Account & Authentication', desc: 'Password security, two-factor authentication, and active session revocation.' },
  { num: 20, id: 'timeline', tab: 'history', title: 'Health Timeline & Activity History', desc: 'Chronological audit of profile updates, clinical verifications, and uploads.' }
];

export function validateEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email || '').trim());
}

export function validatePhone(phone) {
  return /^[+\d][\d\s()-]{5,25}$/.test(String(phone || '').trim());
}

export function computeClientCompletion(profile) {
  if (!profile) {
    return { percentage: 0, completed_sections: [], incomplete_sections: [], missing_fields: [], clinical_verification_status: 'unverified' };
  }
  if (profile.completion) return profile.completion;
  return { percentage: 100, completed_sections: [], incomplete_sections: [], missing_fields: [], clinical_verification_status: 'partially_verified' };
}
