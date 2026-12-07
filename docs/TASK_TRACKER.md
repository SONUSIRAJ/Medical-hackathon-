# SUB ROSA — Task Tracker

> Master status tracker using strict statuses: `NOT STARTED` | `IN PROGRESS` | `BLOCKED` | `TESTING` | `COMPLETED`.

## SET 01 & SET 02 — Architecture & Interactive Frontend
| Feature | Tasks | Status | Dependencies | Files | Test Results | Remaining Issues |
|---|---|---|---|---|---|---|
| Project Analysis & Architecture | 6-page PDF audit + 9 docs | COMPLETED | Reference PDF | `docs/*.md` | Verified structure | None |
| White-Background UI Shell | Tokens, left sidebar, header, responsive drawer | COMPLETED | Design tokens | `index.html`, `src/styles/*.css`, `src/components/*.js` | Module & CSS refs verified | Live Chrome DevTools blocked (`DevToolsActivePort` disabled on host) |

## SET 03 — Feature Development & Integration Boundaries

| Phase / Feature | Tasks | Status | Dependencies | Files | Test Results | Remaining Issues |
|---|---|---|---|---|---|---|
| **A. Core App & Auth** | Routing, Login/Register modal, Profile, Settings, Notifications, Bearer/Demo RBAC | COMPLETED | FastAPI + Store | `src/components/Sidebar.js`, `src/services/apiClient.js`, `backend/app/routers/api.py`, `backend/app/services/security.py` | Backend auth/RBAC tests passed | Live Supabase Auth project keys not yet configured |
| **B. Patient Info Management** | Profile validation, symptoms/history wizard, provenance separation | COMPLETED | Phase A | `src/pages/PatientProfilePage.js`, `src/pages/SymptomsHistoryPage.js`, `backend/app/models/schemas.py` | Validation 422/200 tested | None |
| **C. Medical Document Mgmt** | Multipart upload, MIME/size/header checks, drag-drop, real preview, delete confirm | COMPLETED | Phase A | `src/pages/MedicalDocumentsPage.js`, `backend/app/services/storage.py`, `backend/app/services/document_processor.py` | Upload/validation/download/delete passed | Seeded demo entries lack binary originals |
| **D. Document Processing** | PDF stream extraction, Pillow image validation, optional Tesseract adapter, gaps | COMPLETED | Phase C | `backend/app/services/document_processor.py` | PDF stream extraction passed | `tesseract` / `pdftotext` CLI not installed on host (falls back honestly) |
| **E. Prescription Summary** | Add/edit prescription, schedule, language lock, clinician verify gate | COMPLETED | Phase A, C | `src/pages/PrescriptionSummaryPage.js`, `backend/app/routers/api.py` | CRUD + 403/200 verify gate passed | Handwritten Rx OCR depends on external OCR engine |
| **F. Early Risk Review (Innov. 01)** | 11-step sequence, doc selection, uncertainty cards, clinician sign-off + audit log | COMPLETED | Phase B, D | `src/pages/EarlyRiskReviewPage.js`, `src/pages/ClinicalReviewPage.js` | Clinician sign-off & audit passed | Uses demo placeholders until Phase 3 RAG |
| **G. Medical Report Generation** | ReportLab PDF export, print view, JSON export, provenance sections | COMPLETED | Phase B, D, F | `backend/app/services/pdf_report.py`, `src/pages/MedicalReportsPage.js` | Real `%PDF` binary output verified | None |
| **H. Multilingual Assistant** | Chat UI, language switch, loading/error states, clear chat, provider adapter | COMPLETED | Phase A | `src/pages/AiAssistantPage.js`, `backend/app/services/assistant_adapter.py` | Safety refusal test passed | Live LLM API key not connected (adapter ready) |
| **I. Heart Rate (Innov. 02)** | Isolated WebRTC capture, ROI, bandpass/SQI processor, honest unavailable state | COMPLETED | Isolated module | `src/rppg/*.js`, `src/pages/HeartRatePage.js` | Node signal processor tests passed | Live webcam hardware test requires user camera session |
| **J. Security & DB Policies** | Supabase schema, PostgreSQL RLS policies, `.env.example`, audit log | COMPLETED | None | `database/schema.sql`, `database/rls_policies.sql`, `.env.example` | SQL authored; RBAC API tested | Apply SQL to live Supabase instance when provisioned |
| **Master Patient Profile (20 Sections)** | Normalized 30-table SQLite DB, Dynamic Completion Engine, 8-tab 20-section UI, unsaved-changes guard, clinician verify, caregiver expiry, DPDP consent, 2FA/sessions | COMPLETED | Phase A, J | `backend/app/db/sqlite_db.py`, `backend/app/routers/profile_api.py`, `backend/app/services/completion.py`, `src/pages/PatientProfilePage.js`, `src/pages/profile/*` | Full 15-step workflow + RBAC + expiry + session revocation tested | Live Supabase sync when cloud keys provided |
| **Grok Voice + Qdrant RAG + Memory + History** | Ephemeral token `/api/voice/session`, `pcm-worklet.js`, `grokVoiceClient.js`, local Qdrant + `pypdf` RAG, `user_memories`, `conversations`/`messages` | COMPLETED (Ready for `XAI_API_KEY`) | Phase C, H | `backend/app/routers/voice_api.py`, `backend/app/services/rag.py`, `backend/app/services/memory.py`, `src/services/grokVoiceClient.js`, `public/pcm-worklet.js`, `src/pages/AiAssistantPage.js` | Qdrant RAG, memory CRUD, conversation CRUD, unconfigured voice boundary tested | Live `wss://api.x.ai/v1/realtime` audio requires `XAI_API_KEY` in `.env` |
| **Future RAG Boundary** | Ingestion, chunking, embeddings, vector search, attribution contracts | COMPLETED (Contract) | Phase F | `backend/app/contracts/rag.py` | `not_configured` contract tested | Live vector store & medical corpus scheduled Phase 3 |
| **Future Automation Boundary** | Event contracts & consent/clinician-oversight gates (SMS, alerts) | COMPLETED (Contract) | Phase A, J | `backend/app/contracts/automation.py` | Consent/approval gate tested | External SMS gateway scheduled Phase 4 |
