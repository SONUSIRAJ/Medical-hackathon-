# SUB ROSA — Feature Specification

> Master inventory of all platform features. No proposed feature is omitted. Priority tiers separate core MVP delivery from advanced and future capabilities. See [DEVELOPMENT_ROADMAP.md](./DEVELOPMENT_ROADMAP.md) for sequencing.

## Classification Key
- **Essential:** Required for core prototype value, safety, and end-to-end demo (`Upload → Understand → Review → Follow up` + rPPG MVP).
- **Supporting:** High-value usability, communication, and organization tools enhancing the core workflow.
- **Advanced:** Deeper AI/RAG grounding, automated extraction, and clinical analytics requiring curated corpora or specialized APIs.
- **Future Integration:** External hardware/telephony/production-scale integrations planned post-hackathon MVP.

---

## 1. Patient Features

| Feature | Priority | Description & Acceptance Criteria | Dependencies |
|---|---|---|---|
| **Patient Registration** | Essential | Account creation with email/phone, role assignment (`patient`), consent acknowledgement of prototype non-diagnostic notice. | Supabase Auth |
| **Secure Login** | Essential | Authenticated session management, password reset, protected route guards. | Supabase Auth |
| **Patient Profile** | Essential | Demographics, preferred language, emergency contact, baseline allergies/conditions. | Auth, PostgreSQL + RLS |
| **Health History** | Essential | Structured past conditions, surgeries, chronic illnesses, family history entries with timestamps. | Auth, PostgreSQL + RLS |
| **Symptoms Entry** | Essential | Guided symptom intake (description, onset, duration, severity) with missing-context prompts; labeled `patient_provided`. | Profile, Auth |
| **Medical Document Upload** | Essential | Upload PDF reports, lab sheets, prescriptions, and supported medical photos with file-type/size validation and preview. | Object Storage, Auth |
| **Medical Report Organization** | Supporting | Chronological & category-grouped view (Labs, Prescriptions, Scans, Notes) linking back to source files. | Document Upload, Parser |
| **Prescription Summary** | Supporting | Plain-language breakdown of extracted medications, dosage, timing, and verification caution banner. | OCR/PDF Parser, LLM |
| **Patient Health Dashboard** | Essential | Central `SUB ROSA HEALTH HUB` showing upload status, organized summary, rPPG history, and clinician review status. | Auth, Records DB |
| **PDF Report Generation** | Supporting | Export concise, provenance-labeled patient summary PDF (including safety disclaimer and clinician status) for clinic visits. | Backend PDF service |
| **Multilingual Assistant** | Supporting | Chat/Q&A interface supporting multiple languages for explaining uploaded terms and guiding platform use (non-diagnostic). | LLM API, Translation/Prompt guardrails |
| **Follow-up Information** | Essential | Display clinician-confirmed next steps, suggested clinic tests to discuss, and upcoming check-in reminders. | Clinician Review |

---

## 2. Clinical Support Features

| Feature | Priority | Description & Acceptance Criteria | Dependencies |
|---|---|---|---|
| **Organized Patient Records** | Essential | Unified clinician view aggregating patient symptoms, history, uploaded files, and extracted values in one screen. | Patient Intake, Storage, RLS |
| **Patient Information Review** | Essential | Structured review workspace displaying source files side-by-side with extracted summaries. | Clinician Role Auth |
| **Evidence-Linked Findings** | Advanced | Display AI-flagged patterns linked directly to retrieved medical reference passages/citations (never standalone claims). | RAG + Vector Search |
| **Uncertainty Display** | Essential | Persistent visibility of missing data, low-confidence extractions, signal quality warnings, and non-diagnostic disclaimers. | Processing Pipeline, UI Tokens |
| **Clinician Review** | Essential | Clinician actions to confirm, annotate, edit, or dismiss flagged items and record clinical next steps (`clinician_confirmed`). | Clinician Role Auth, DB |
| **Review History** | Supporting | Chronological audit log of past clinician reviews, edits, timestamps, and status changes. | PostgreSQL Audit Table |
| **Suggested Follow-up Questions** | Supporting | Contextual questions and diagnostic tests suggested for the clinician to evaluate with the patient. | AI Layer / RAG |
| **Human Oversight** | Essential | Architectural gate ensuring no risk flag or patient recommendation is finalized without clinician review attribution. | RBAC + Workflow State |

---

## 3. Platform Features

| Feature | Priority | Description & Acceptance Criteria | Dependencies |
|---|---|---|---|
| **Authentication** | Essential | Secure sign-up, login, session refresh, and logout across Patient and Clinician roles. | Supabase Auth |
| **Role-Based Access (RBAC)** | Essential | Strict separation of `patient`, `clinician`, and `admin` permissions enforced both in API and database. | Auth + JWT Claims |
| **Secure Data Storage** | Essential | PostgreSQL relational records + private file buckets protected at row/object level. | Supabase / PostgreSQL |
| **Access Control (RLS)** | Essential | Row-Level Security ensuring patients read/write only their own records and clinicians access only authorized/assigned patients. | PostgreSQL RLS Policies |
| **Document Management** | Supporting | View metadata, categorize, rename, or delete user-owned documents with audit trace. | Storage + Records DB |
| **Notifications** | Supporting | In-app status alerts (e.g., report processed, clinician review completed, missing info needed). | Backend Events / DB |
| **Discharge SMS Integration** | Future Integration | Care-team-triggered SMS reminders for follow-up visits and medication schedules after discharge/review. | SMS Gateway (e.g., Twilio/MSG91) |
| **Responsive Interface** | Essential | Mobile-first, accessible UI adapting cleanly across phone, tablet, and desktop viewports. | HTML5/CSS3/JS |

---

## 4. Innovation Features

| Feature | Priority | Description & Acceptance Criteria | Dependencies |
|---|---|---|---|
| **Early Risk Identification Workflow** | Essential (Core) / Advanced (Full RAG) | End-to-end intake → extraction → cautious pattern summary → clinician review workflow with 5-layer provenance. | Backend API, AI Layer, DB |
| **Medical Document Understanding** | Advanced | Automated PDF text parsing, OCR for scanned reports/prescriptions, and computer vision preprocessing for supported images. | Python OCR/PDF/CV stack |
| **Future RAG-Based Retrieval** | Advanced | Embedding pipeline + vector database retrieval over curated clinical guidelines to ground observations with citations. | Embeddings, Vector Store, Curated Corpus |
| **Camera-Based rPPG Monitoring** | Essential (Isolated Module) | 9-step contactless pulse estimation (camera → face/ROI → RGB signal → bandpass filter → SQI → BPM + limitations). | Browser Camera API, JS/Python Signal Processing |
| **Future IoT Integration** | Future Integration | Ingestion of readings from clinically validated wearables, BP monitors, and pulse oximeters alongside rPPG validation logs. | BLE / Device APIs, Validation Schema |
