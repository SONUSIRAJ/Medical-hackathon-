# SUB ROSA — Innovation Analysis

> This document covers Innovation 01, Innovation 02 (kept strictly isolated from Innovation 01), and high-value innovation opportunities. For system boundaries see [SYSTEM_ARCHITECTURE.md](./SYSTEM_ARCHITECTURE.md).

---

## 1. Innovation 01 — AI-Assisted Early Identification of Serious Health Risks

### 1.1 End-to-End Workflow

#### Stage A: Patient Information Intake
- **Structured inputs:** Current symptoms (onset, duration, severity), medical history, existing conditions, active medications/prescriptions.
- **Unstructured uploads:** Previous medical reports, laboratory results (PDF/images), and supported clinical/external photos.

#### Stage B: Information Processing
1. **Document ingestion:** File validation (MIME type, size, malware/integrity checks) and encrypted storage.
2. **PDF parsing & OCR extraction:** Extract text from digital PDFs and scanned reports/prescriptions; handle supported image inputs via computer vision/OCR pre-processing.
3. **Information organization:** Normalize extracted facts into a chronological clinical timeline (vitals, labs, meds, symptoms).
4. **Missing information detection:** Flag incomplete dates, missing units, illegible scans, or absent baseline history so patients/clinicians know what is missing before review.

#### Stage C: Evidence-Guided Review (RAG)
1. **Knowledge retrieval:** Query curated, trusted medical reference passages using embeddings + vector search (RAG) rather than relying on ungrounded free-form LLM generation.
2. **Pattern flagging:** Cross-reference combined symptoms, history, and extracted lab/report findings against retrieved references to highlight possible patterns needing clinical attention.
3. **Uncertainty & gap surfacing:** Explicitly attach confidence limitations, conflicting records, and missing context alongside every observation.
4. **Follow-up prompts:** Generate suggested questions and clinic tests for the clinician and patient to discuss.

#### Stage D: Results & Clinician Review
- Organized patient record view + timeline.
- Evidence-linked observations with citations to retrieved reference passages.
- Explicit missing-information checklist.
- Suggested next-step prompts.
- Dedicated **Clinician Review Interface** where a qualified professional reviews, edits, confirms, or dismisses flags and records final next steps.

### 1.2 Medical Safety & Provenance Model
Every data object rendered or stored in Innovation 01 MUST carry one of five immutable provenance tags:
1. `patient_provided` — Direct self-reported symptoms/history.
2. `extracted` — Machine-parsed text/values from uploaded files (requires source page/file link).
3. `evidence_supported` — Observations backed by retrieved reference passages (requires citation ID).
4. `ai_suggested` — Proposed follow-up questions or patterns (clearly labeled non-diagnostic).
5. `clinician_confirmed` — Signed off by a verified clinician.

**Hard guardrails:** Never diagnose cancer or any condition; never output fabricated disease probabilities; never present AI output as clinical certainty.

---

## 2. Innovation 02 — Camera-Based Contactless Heart-Rate Monitoring (rPPG)

> **Module Isolation Rule:** Innovation 02 operates as a standalone signal-processing module. Its video/frame pipeline, ROI tracking, and BPM estimation must NOT share state, prompts, or processing logic with Innovation 01.

### 2.1 Nine-Step rPPG Pipeline
1. **Camera capture:** Request user-consented webcam/phone camera stream (`getUserMedia`) at stable frame rate (target ≥30 fps).
2. **Face detection:** Detect face bounding box in-frame and verify single-subject stability.
3. **Skin-region selection (ROI):** Isolate forehead and cheek regions while excluding eyes, mouth, background, and hair.
4. **Colour signal extraction:** Compute per-frame spatial average of RGB channels (with green channel / POS / CHROM chrominance projection) across selected skin ROIs.
5. **Signal processing & filtering:** Detrend baseline drift, apply bandpass filtering for physiological heart-rate band (typically 0.7–3.5 Hz / 42–210 BPM), and suppress motion artifacts.
6. **Signal quality assessment (SQI):** Evaluate ambient brightness, motion magnitude, face-tracking stability, and spectral SNR before accepting a reading.
7. **Heart-rate estimation:** Estimate dominant pulse frequency via FFT / peak detection over a sliding window (e.g., 10–15 seconds).
8. **Measurement confidence & limitations:** Display signal-quality score (`Low / Moderate / Good`) and explicitly warn that lighting, skin motion, camera sensor compression, and frame drops affect accuracy. Reject or flag low-SQI captures instead of showing misleading BPM numbers.
9. **Comparison with validated medical equipment:** Require clear prototype disclaimer and optional side-by-side comparison logging field against a clinical pulse oximeter / ECG / BP cuff.

---

## 3. Innovation Opportunities (Beyond Basic Implementation)

| # | Opportunity | Existing Problem | Proposed Solution | How It Works | Required Tech | Complexity | Dependencies | Limitations | Target Phase |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **Source-Linked Clinical Timeline & Conflict Highlighter** | Patients upload unsorted PDFs/images; clinicians waste time hunting for dates and contradictory values. | Chronological timeline linking every extracted value back to the exact uploaded file/page snippet plus conflict alerts. | OCR/parser tags dates & entities; timeline UI groups by date and highlights conflicting meds/values for clinician verification. | Python parser/OCR, structured JSON schema, frontend timeline component. | Medium | Document parsing pipeline, storage links. | Poor scan quality lowers date-extraction accuracy; requires manual edit fallback. | Phase 2–3 (Core Enhancement) |
| 2 | **Pre-Capture rPPG Environment Preflight Gate** | Users run rPPG in dim light or while moving, producing noisy or false BPM estimates. | Real-time 3-check preflight meter (lighting, stillness, face framing) that gates capture until conditions are usable. | Client-side luminance histogram, landmark jitter delta, and ROI coverage checks run before the measurement window starts. | Browser Canvas/WebRTC, face landmark detector. | Low–Medium | Camera permissions, face detection library. | Cannot overcome severe hardware compression or extreme backlight without user repositioning. | Phase 2 (rPPG MVP) |
| 3 | **Read-Back Vernacular Prescription Cards** | Patients misread dosages, schedules, and warning signs—especially in regional languages. | Structured visual medication schedule (morning/afternoon/night icons) translated with deterministic dosage preservation. | Extract drug/dose/frequency into structured fields; translate only instructions while locking numeric dosages and drug names; clinician/patient reviewable. | Structured extraction, translation/LLM API, schema validator. | Medium | OCR/LLM API, verified medical glossary. | Handwritten prescriptions remain error-prone and require explicit "verify with pharmacist/doctor" lock. | Phase 3 (Supporting) |
| 4 | **Teach-Back & Symptom Completeness Prompts** | Patient intakes miss critical context (duration, red-flag context, allergies), weakening clinician prep. | Adaptive checklist that asks clarifying intake questions when key fields are empty before submission. | Rule-based completeness checker inspects intake JSON + uploaded document types and prompts targeted optional fields. | Frontend/backend validation rules (deterministic, non-diagnostic). | Low | Intake form schema. | Must stay strictly observational—never sound like triage or diagnosis. | Phase 1–2 (Essential) |
| 5 | **Clinician One-Click Audit Trail & Uncertainty Diff** | Clinicians hesitate to adopt AI summaries without knowing what changed or why a flag exists. | Immutable audit log tracking AI flag → clinician confirmation/dismissal + mandatory reason tag on overrides. | Append-only DB audit table recording actor, timestamp, provenance tag, and reference citations. | PostgreSQL + RLS audit triggers/policies. | Low–Medium | Supabase Auth + DB schema. | Adds minor UI steps for clinician sign-off; mitigated with quick-action chips. | Phase 2–3 (Clinical Trust) |
| 6 | **Validated Peripheral Calibration Mode (IoT-Ready)** | rPPG lacks clinical validation out of the box. | Side-by-side calibration & validation log comparing rPPG reading with a finger pulse oximeter or future BLE wearable. | Dual-entry card storing timestamped `rppg_bpm`, `sqi`, and `reference_device_bpm` to measure error margin across sessions. | Frontend UI + DB table; future Web Bluetooth / BLE gateway. | Low (manual) / High (BLE) | Database storage; future IoT hardware. | Manual entry initially; automated BLE depends on browser/device support. | Manual: Phase 2; BLE: Phase 4 (Future) |
