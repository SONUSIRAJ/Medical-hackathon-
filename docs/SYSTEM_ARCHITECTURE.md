# SUB ROSA — System Architecture

> Defines strict module boundaries across Frontend, Backend, Database, AI Layer, and Additional Services. Technology selections are detailed in [TECH_STACK.md](./TECH_STACK.md).

## 1. High-Level Modular Architecture

```
+-----------------------------------------------------------------------+
|                         FRONTEND (HTML5 / CSS3 / JS)                  |
|  - Auth & Role Views (Patient Hub / Clinician Review)                 |
|  - Intake Forms, File Uploader, Timeline, Provenance Cards            |
|  - Isolated rPPG Capture & Live Signal Quality Module                 |
+-----------------------------------+-----------------------------------+
                                    | HTTPS / REST API (JWT Bearer)
                                    v
+-----------------------------------------------------------------------+
|                        BACKEND API LAYER (Python)                     |
|  - Request validation, RBAC enforcement, rate limiting                |
|  - Case Orchestrator (Upload -> Understand -> Review -> Follow up)    |
|  - Document Processing Service (PDF parse, OCR, Image prep)           |
|  - Provenance Tagging & Medical Safety Guardrails                     |
+------------+----------------------+---------------------+-------------+
             |                      |                     |
             v                      v                     v
+--------------------+  +-----------------------+  +--------------------+
|  DATABASE & AUTH   |  |       AI LAYER        |  | ADDITIONAL SERVICES|
|  (Supabase/PG+RLS) |  |  (LLM + RAG + Vector) |  | - PDF Generator    |
|  - Profiles/Roles  |  |  - Embeddings         |  | - Notification Bus |
|  - Patient Cases   |  |  - Vector Search      |  | - SMS Gateway      |
|  - Documents Meta  |  |  - Citation Grounding |  | - rPPG Signal Svc  |
|  - Review & Audit  |  |  - Multilingual Chat  |  |   (if server-side) |
+--------------------+  +-----------------------+  +--------------------+
```

---

## 2. Boundary Responsibilities

### 2.1 Frontend Layer
- **Pages & Layouts:** Public landing/overview, Auth views, Patient Health Hub, Clinician Review Dashboard, Contactless rPPG Check, Document Manager.
- **Rules:**
  - Never holds service-role database keys, LLM API keys, or SMS secrets.
  - Enforces visual separation of the 5 provenance tiers and renders clinical caution banners on all AI/rPPG outputs.
  - Keeps **Innovation 02 (rPPG)** in a self-contained module (`rppg/`) isolated from Innovation 01 state.

### 2.2 Backend Layer (Python APIs)
- **Responsibilities:**
  - Validates JWTs and enforces role permissions before processing requests.
  - Runs deterministic pre-checks (file type/size limits, missing-field detection) before calling AI services.
  - Orchestrates document parsing/OCR and passes sanitized text to the AI layer.
  - Guarantees every AI response passes through a **Safety & Schema Validator** (strips unsupported diagnostic claims/probabilities, enforces citation fields and uncertainty metadata).

### 2.3 Database & Storage Layer (Supabase / PostgreSQL + RLS)
Core logical entities:
- `users_profiles`: User ID, role (`patient` | `clinician` | `admin`), preferred language, non-sensitive metadata.
- `patient_cases`: Case ID, patient ID, assigned clinician ID, workflow status (`uploaded` | `processed` | `pending_review` | `reviewed` | `followed_up`).
- `patient_inputs`: Symptoms, medical history, existing conditions (`provenance = patient_provided`).
- `medical_documents`: Storage path, category (`lab` | `prescription` | `scan` | `image`), extracted text (`provenance = extracted`), missing-info flags.
- `ai_observations`: Pattern flags, uncertainty notes, suggested follow-up questions, retrieved reference IDs (`provenance = evidence_supported` | `ai_suggested`).
- `clinician_reviews`: Clinician ID, confirmation/dismissal decisions, notes, next steps (`provenance = clinician_confirmed`).
- `rppg_measurements`: Isolated pulse estimate records (`bpm`, `signal_quality`, `lighting_ok`, `reference_device_bpm`, timestamp).
- `audit_logs`: Immutable record of access, document changes, AI runs, and clinician sign-offs.

**Security:** Private storage buckets with signed URLs; PostgreSQL Row-Level Security (RLS) on every patient-facing table.

### 2.4 AI Layer (Isolated Service Module)
- **Document Understanding:** PDF text extraction, OCR for scanned reports/handwritten-assisted checks, image metadata/CV pre-processing.
- **RAG Pipeline (Phase 3+):** Chunking & embedding trusted medical reference corpora → Vector similarity search → Grounded prompt assembly with strict non-diagnostic system constraints.
- **Multilingual Assistant:** Translates/explains patient-facing guidance while preserving exact clinical numbers/dosages and routing medical queries through safety guardrails.

### 2.5 Additional Services (Plug-in Adapters)
- **PDF Generation Service:** Compiles patient-friendly + clinician-ready structured summaries with timestamps and provenance badges.
- **Notifications & Discharge SMS Adapter:** Interface behind a service abstraction (`notification_service`) so in-app alerts work immediately and SMS (e.g., Twilio/MSG91) plugs in only when care-team approved.
- **rPPG Processing Module:** Runs client-side (Canvas/WebRTC + JS signal processing) by default for low latency and zero video-upload privacy risk; optional server adapter only for numeric signal validation/logging (never storing raw facial video by default).
- **Future IoT Adapter:** Normalized vital-sign ingestion contract (`source_device`, `validated_flag`, `timestamp`, `value`) ready for wearables/oximeters.
