# ADITYA — System Architecture

## Overview
- **Backend:** FastAPI (`backend/app/main.py`) with SQLite (`backend/app/db/sqlite_db.py`) and local Qdrant (`backend/app/services/rag.py`).
- **Frontend:** Vanilla ES modules (`src/main.js`, `src/services/apiClient.js`, `src/pages/*`, `src/components/*`).

## Laboratory Intelligence Data Flow
1. **Upload:** `POST /api/labs/scan` validates auth (`get_current_user`), patient write access (`check_patient_access`), MIME type (`JPEG/PNG/WEBP/PDF`), and size (20 MB max), then logs an audit event.
2. **PDF / Image Preparation:** `lab_pipeline.py` converts PDFs via `pdf2image` (or `pypdf` text fallback) and reuses `prescription_scanner/quality.py`, `preprocess.py`, and `ocr_engine.py` (PaddleOCR).
3. **Extraction & Validation:** `LabExtractor` parses canonical test names, values, comparators, units, and explicit reference ranges with `source_line_id` and `page_number`. `LabValidator` retains abnormal results and flags low-confidence or out-of-range items with `review_needed=True`.
4. **Persistence & Review:** Results are stored in `lab_report_scans` and `lab_results`. Clinicians use `PATCH /api/labs/results/{id}`, `POST /api/labs/results/{id}/verify`, and `POST /api/labs/scans/{id}/approve` (each writing to `lab_result_audits`).
5. **Trending & UI:** `GET /api/labs/results/history/{test_name}` powers chronological parameter trending in `src/pages/LabReportsPage.js` (`#/lab-reports`).
