# SUB ROSA — Technology Stack

> Aligned strictly with Page 6 (`Technology Behind the Experience`) of the reference PDF. No unrequested framework swaps or heavy dependencies.

## 1. Core Stack Overview

| Layer | Technologies (From Reference PDF) | Purpose & Rationale |
|---|---|---|
| **Frontend** | HTML5, CSS3, JavaScript (modular ES modules) | Simple, fast, accessible web interface with direct browser Camera/WebRTC access for rPPG and zero heavy framework lock-in. |
| **Backend** | Python + REST APIs (e.g., FastAPI) | Connects specialist processing (OCR, PDF parsing, RAG, signal validation, PDF generation) cleanly behind typed API endpoints. |
| **Database, Auth & Access Control** | Supabase (PostgreSQL, Supabase Auth, Private Storage, Row-Level Security) | Structured relational medical records, fine-grained RLS isolation per patient/clinician, and built-in auth. |
| **AI & Retrieval Layer** | LLMs, RAG, Embeddings, Vector Search (e.g., pgvector) | Retrieves grounded passages from trusted medical references instead of relying on ungrounded free-form generation. |
| **Document & Image Processing** | PDF parsing + OCR + Computer Vision preprocessing | Extracts structured text and values from uploaded lab reports, prescriptions, and supported images. |
| **Contactless Pulse (rPPG)** | Browser camera capture + rPPG signal processing (JS / optional Python verification) | Tracks subtle facial skin colour variations and filters noise to estimate heart rate without wearables. |
| **Output & Communications** | PDF generation library + SMS integration adapter | Produces concise downloadable patient summaries and care-team-led follow-up reminders. |

## 2. Architectural Separation Principles
- **No direct DB/AI calls from browser for privileged logic:** All LLM/RAG calls, OCR processing, and SMS triggers execute on the Python backend.
- **Client-side rPPG video privacy:** Camera frames stay in browser memory for ROI extraction; raw video is never uploaded or persisted by default.
- **Pluggable service adapters:** LLM provider, vector store, OCR engine, and SMS provider sit behind Python service interfaces so hackathon prototypes can swap providers or run mock/sample modes cleanly.

## 3. Required Environment Variables (Names Only — Never Commit Values)
| Variable Name | Layer | Purpose |
|---|---|---|
| `SUPABASE_URL` | Frontend (public) / Backend | Supabase project endpoint |
| `SUPABASE_ANON_KEY` | Frontend (public) | Client auth with RLS enforcement |
| `SUPABASE_SERVICE_ROLE_KEY` | Backend only | Privileged server operations (never exposed to client) |
| `DATABASE_URL` | Backend only | Direct PostgreSQL / pgvector connection string |
| `LLM_API_KEY` | Backend only | Grounded summarization & multilingual assistant API |
| `EMBEDDING_API_KEY` | Backend only | Document & query embedding generation (if external) |
| `SMS_PROVIDER_SID` / `SMS_AUTH_TOKEN` | Backend only | Future care-team-led discharge SMS adapter |
| `APP_ENV` / `ALLOWED_ORIGINS` | Backend only | Environment mode and CORS allowlist |
