# SUB ROSA — Development Roadmap

> Prioritized sequence separating small, independent tasks (Phases 1–2) from complex backend, AI/RAG, and external integrations (Phases 3–4). Implementation starts only after SET 01 approval.

## Key Implementation Challenges & Dependencies
1. **OCR & Prescription Variability:** Scanned/handwritten prescriptions vary wildly; requires clear confidence indicators and manual correction before AI review.
2. **RAG Corpus Quality & Licensing:** Evidence-guided review is only as trustworthy as its curated medical reference sources; requires verified public clinical guidelines before enabling live retrieval.
3. **rPPG Lighting & Motion Sensitivity:** Browser frame-rate drops and poor lighting distort PPG signals; requires a strict Signal Quality Index (SQI) gate rather than forcing a BPM number.
4. **RLS & Cross-Role Privacy:** Clinician access must be scoped explicitly to assigned/consented cases while preventing cross-patient data leaks.
5. **Medical Safety Enforcement:** Deterministic post-processing guardrails must block diagnostic claims or fabricated probabilities from LLM outputs.

---

## Phase 1 — Foundation & Independent UI Prototype (Low Dependency)
*Goal: Clean repository structure, design tokens, accessible static flows with clearly marked synthetic sample data.*
1. Initialize git repository, folder structure (`frontend/`, `backend/`, `docs/`, `tests/`), `.gitignore`, and `.aiignore`.
2. Implement `DESIGN_REQUIREMENTS.md` tokens (`tokens.css`) and reusable UI primitives (cards, provenance badges, caution banners, modal/tabs).
3. Build core responsive pages with synthetic sample data:
   - Public overview & safety notice
   - Patient Health Hub (`Upload → Understand → Review → Follow up`)
   - Symptoms & history intake forms with missing-field prompts
   - Clinician Review workspace UI (5-layer provenance view + action controls)
4. Build isolated **Innovation 02 (rPPG)** frontend module: camera permission flow, face/ROI guide, preflight quality checks, simulated/live signal waveform, BPM + limitations display.

## Phase 2 — Core Backend, Auth & Secure Storage (Medium Dependency)
*Goal: Real authentication, RLS-protected records, file uploads, and clinician review persistence.*
1. Configure Supabase project schema (`users_profiles`, `patient_cases`, `patient_inputs`, `medical_documents`, `clinician_reviews`, `rppg_measurements`, `audit_logs`) and RLS policies.
2. Connect Frontend Auth & Role-Based Routing (`patient` vs `clinician`).
3. Stand up Python API service (health check, JWT verification, file upload validation, case state transitions).
4. Implement real PDF/OCR extraction pipeline (digital PDF parser + OCR fallback) storing `extracted` text linked to source files.
5. Implement PDF summary export for patient visits.

## Phase 3 — AI Grounding, RAG & Multilingual Support (High Dependency)
*Goal: Evidence-guided pattern flagging with citations, uncertainty surfacing, and multilingual assistant.*
1. Curate and ingest trusted medical reference passages into pgvector/vector store.
2. Build RAG retrieval + safety-validated LLM observation generator (`evidence_supported` + `ai_suggested` + `uncertainty` + `next_step_prompts`).
3. Add deterministic safety filter rejecting diagnostic claims or unsupported probabilities.
4. Integrate Multilingual Assistant with dosage/number preservation checks.
5. Connect Clinician Review actions (`confirm` / `dismiss` / `next_steps`) with immutable audit trail.

## Phase 4 — Future Integrations & Clinical Validation (Post-MVP)
*Goal: External messaging, IoT peripherals, and hardened validation.*
1. Care-team-led Discharge SMS integration behind approval workflow.
2. rPPG side-by-side calibration study module against validated pulse oximeters.
3. IoT device adapter (validated wearables, BP monitors, pulse oximeters).
4. Automated end-to-end tests, security/RLS penetration audit, and accessibility audit.
