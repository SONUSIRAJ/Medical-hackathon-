# SUB ROSA — Project Overview

> **Workspace State:** Greenfield. `/Users/sonusiraj/Desktop/ADITYA HACKTHON` currently contains no existing source code or git repository; specifications below are derived from the 6-page reference PDF (`SUB_ROSA_Medical_Hackathon_Illustrated_Refined.pdf`) and product requirements.

## 1. Purpose & Mission
**SUB ROSA** (*Team SUB ROSA, MVGR College of Engineering*) is a student healthcare innovation platform designed to bridge two everyday clinical and patient-care gaps through one connected health hub:
1. **Earlier clinical attention** by uniting fragmented patient context (symptoms, history, reports, prescriptions, supported images) with evidence-guided retrieval for clinician review (**Innovation 01**).
2. **Easier everyday monitoring** by offering a contactless, camera-based pulse rate estimate without requiring dedicated wearables or finger clips (**Innovation 02**).

Core patient journey: **`Upload → Understand → Review → Follow up`**.

## 2. Healthcare Problems Addressed
- **Fragmented medical records:** Symptoms, past medical history, prescriptions, lab reports, and scans are stored separately; a single report rarely reveals cross-record patterns.
- **Delayed risk recognition & patient uncertainty:** Patients often do not know which combined findings warrant timely clinical follow-up.
- **Equipment barriers to pulse checks:** Dedicated pulse oximeters or wearables are unavailable, uncharged, or inconvenient for quick everyday checks.
- **Post-visit drop-off & language barriers:** Complex prescriptions and discharge instructions are hard to parse across diverse languages, leading to missed follow-ups.

## 3. Intended Users
| Role | Primary Needs |
|---|---|
| **Patient** | Upload records, enter symptoms/history, read plain-language & multilingual summaries, run contactless pulse checks, download concise PDF summaries, receive follow-up SMS reminders. |
| **Clinician** | Inspect organized records, view evidence-linked pattern flags with explicit uncertainty, review suggested follow-up questions/tests, record confirmed clinical decisions. |
| **Care Team / Admin** | Manage role-based access, verify discharge follow-up reminders, monitor audit logs and platform safety. |

## 4. Capability Boundaries (Independent vs. Integrated)
| Category | Can Work Independently (Local / Frontend / Standalone) | Requires Backend / External Integration |
|---|---|---|
| **UI & Navigation** | Responsive landing, role views, form validation, accessibility, static sample data previews | Authenticated user sessions and persistent patient records |
| **Innovation 02 (rPPG)** | Client-side camera capture, face/ROI selection, signal extraction/filtering demo | Optional server-side signal verification, persistent reading logs, IoT sync |
| **Innovation 01 (Risk Review)** | Structured intake forms, file validation, 5-layer provenance UI rendering | OCR/PDF parsing, LLM structuring, RAG vector retrieval, clinician review persistence |
| **Platform Services** | Print-ready layout previews | Supabase Auth + RLS storage, PDF generation service, SMS gateway, multilingual LLM API |

## 5. Non-Negotiable Medical & Data Safety Rules
- **Not a diagnostic tool:** Prototype decision-support only. Must never diagnose cancer or any disease, emit unsupported disease probabilities, fabricate findings, or claim clinical-grade accuracy.
- **Human-in-the-loop:** Qualified clinicians make all diagnostic and treatment decisions.
- **Strict provenance separation:** UI and APIs must visually and structurally distinguish:
  1. Patient-provided information
  2. Extracted information (OCR/PDF)
  3. Evidence-supported observations (RAG)
  4. AI-generated suggestions
  5. Clinician-confirmed findings
- **Privacy:** Never commit secrets or real patient data (use clearly marked synthetic sample data only).

## 6. Documentation Map
| Document | Single Responsibility |
|---|---|
| [INNOVATION_ANALYSIS.md](./INNOVATION_ANALYSIS.md) | Deep breakdown of Innovation 01, Innovation 02 (isolated), and vetted innovation opportunities |
| [FEATURE_SPECIFICATION.md](./FEATURE_SPECIFICATION.md) | Full feature inventory classified by priority tier and acceptance criteria |
| [SYSTEM_ARCHITECTURE.md](./SYSTEM_ARCHITECTURE.md) | Modular boundaries across Frontend, Backend, Database, AI Layer, and Services |
| [USER_WORKFLOWS.md](./USER_WORKFLOWS.md) | Role journeys, clinical review states, and rPPG capture flow |
| [DESIGN_REQUIREMENTS.md](./DESIGN_REQUIREMENTS.md) | Visual tokens from the reference PDF, layout, accessibility, and safety UI |
| [TECH_STACK.md](./TECH_STACK.md) | Approved stack, rationale, and environment variable names |
| [DEVELOPMENT_ROADMAP.md](./DEVELOPMENT_ROADMAP.md) | Phased sequence separating independent tasks from complex integrations |
| [TASK_TRACKER.md](./TASK_TRACKER.md) | Live Done / In Progress / Pending tracker |
