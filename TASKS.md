# ADITYA — Task Backlog

| Task | Status | Notes |
|---|---|---|
| Laboratory Intelligence DB schema (`lab_report_scans`, `lab_results`, `lab_result_audits`) | VERIFIED COMPLETE | Foreign keys, indexes, and constraints verified in SQLite |
| Laboratory extraction, validation, and OCR pipeline (`lab_report_scanner/`) | VERIFIED COMPLETE | Reuses `prescription_scanner` OCR/preprocessing; unit-tested |
| Laboratory API router (`/api/labs/*`) with RBAC & audit logging | VERIFIED COMPLETE | Integration-tested with FastAPI `TestClient` |
| Frontend Lab Reports page (`#/lab-reports`), API client methods, sidebar nav | IMPLEMENTED | Connected to `/api/labs/*` endpoints |
| Full backend & frontend regression test verification | IN PROGRESS | Running full `unittest` suite + `test_frontend_modules.mjs` |
| Install optional `pdf2image` + Poppler for scanned-image PDF rendering | NOT STARTED | Currently uses `pypdf` text extraction fallback when `pdf2image` is absent |
