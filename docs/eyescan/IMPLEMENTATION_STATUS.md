# EyeScan — implementation status

**Branch:** `feature/eyescan` (created from `origin/PranavV1` at `257afec`; `main` and `PranavV1` untouched)
**Last updated:** 19 December 2026

This is the living status file for the AI EyeScan module. It records what has actually been done, what has been measured, and what is still pending. A milestone is only marked complete when its outcome holds — not when files merely exist.

## Creator decisions (approved 19 Dec 2026)

1. Base branch `PranavV1`; work on a separate `feature/eyescan` branch; do not modify `main` or `PranavV1` directly.
2. Keep **SQLite** as the primary database.
3. Reuse the existing authentication, patient access, image storage and audit services.
4. Keep model training code and datasets separate from the production FastAPI runtime.
5. Start dataset preparation with **APTOS 2019** and **IDRiD**; investigate **DeepDRiD** next.
6. Do not download large datasets until storage and access requirements are verified.
7. Resolve and document existing test failures without changing unrelated functionality.
8. Use **Apple MPS** for small local experiments; recommend a cloud GPU when full training becomes necessary.

## Milestone status

| Milestone | Status | Notes |
|---|---|---|
| 0 — Repository audit & integration plan | **Done** (approved 19 Dec) | Report delivered; approved with the decisions above |
| 1 — Dataset registry, acquisition/licence docs, manifest structure, validation tools | **In progress (this milestone)** | Files created; tests run; no data downloaded |
| 2 — Image preprocessing & quality pipeline | Not started | Milestone 1 files must not touch `backend/` or `src/` |
| 3 — Five-class DR baseline model | Not started | Needs datasets obtained; MPS for small runs, cloud GPU for full training |
| 4 — Model evaluation | Not started | No metrics exist yet |
| 5 — Explainability (Grad-CAM) & uncertainty | Not started | |
| 6 — Backend integration (FastAPI routes, SQLite tables) | Not started | Reuse `get_current_user`, `check_patient_access`, `require_clinician`, `log_audit`, upload patterns |
| 7 — Frontend integration (vanilla ES-module pages) | Not started | |
| 8 — Full system testing | Not started | |
| 9 — Research readiness report | Not started | |

## Milestone 1 — what was done

### Files created
- `ml/eyescan/README.md` — research directory layout, separation from runtime, environment notes
- `ml/eyescan/requirements-ml.txt` — training-only dependencies
- `ml/eyescan/datasets/README.md` — dataset folder conventions and manifest column definitions
- `ml/eyescan/datasets/dataset_registry.md` — profiles for APTOS 2019, IDRiD, DeepDRiD, EyePACS, Messidor-2 (source, access, licence, labels, partitions, limitations)
- `ml/eyescan/datasets/dataset_manifest.csv` — header row only (no rows until data is obtained)
- `ml/eyescan/datasets/dataset_statistics.json` — placeholder marking all datasets `not_downloaded`
- `ml/eyescan/datasets/licence_and_provenance.md` — licence obligations, citations, verification checklist
- `ml/eyescan/tools/build_manifest.py` — builds manifest rows + statistics from an images folder and labels CSV
- `ml/eyescan/tools/validate_dataset.py` — validates manifest against files on disk (existence, decode, dimensions, sha256, label range, duplicates, cross-partition duplicate content, patient leakage, unmanifested files)
- `tests/test_eyescan_dataset_tools.py` — 14 unit tests for both tools
- `docs/eyescan/DATASET_ACQUISITION.md` — step-by-step acquisition guide and required creator actions
- `docs/eyescan/DATASET_LICENCES.md` — licence summary and practical rules
- `docs/eyescan/IMPLEMENTATION_STATUS.md` — this file
- `ml/eyescan/datasets/{raw,processed,manifests,evaluation}/.gitkeep` — empty folders kept in Git

### Files modified
- `.gitignore` — ignores `ml/eyescan/datasets/raw/`, `ml/eyescan/datasets/processed/`, `ml/eyescan/models/`, `*.pt`, `*.pth`, `*.onnx`
- `requirements.txt` and `backend/requirements.txt` — added `opencv-python-headless>=4.9.0` and `rapidfuzz>=3.9.0` (previously commented optional); removed those two from the commented list

### Pre-existing test failures resolved (decision 7)
- Before: 65 backend tests → 59 pass, 1 failure + 2 errors (`tests/test_prescription_scanner.py` — quality scorer and drug matcher requiring `opencv`/`rapidfuzz`, which were not in `requirements.txt`), 3 skipped (live Ollama/Groq not running).
- Fix: moved `opencv-python-headless` and `rapidfuzz` into the required dependency list; **no application code changed**.
- After (dependency-installed environment): see the "Test run results" section below (recorded after running in this milestone).

### What was NOT done in Milestone 1
- No dataset downloaded or accessed; no Kaggle/ADCIS account used.
- No model training, no backend routes, no frontend pages, no SQLite schema changes.
- No change to `main` or `PranavV1`.

## Test run results

Recorded on the `feature/eyescan` working tree (Python 3.12, fresh venv with `requirements.txt`; run with `PYTHONDONTWRITEBYTECODE=1`):

| Command | Result |
|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | **79 tests — OK (skipped=3)** — includes the 65 original tests and 14 new EyeScan dataset-tool tests |
| `node --test tests/test_frontend_modules.mjs` | 6/6 pass (unchanged) |

Baseline before this milestone (same environment without opencv/rapidfuzz): 65 tests → 59 pass / 1 fail / 2 error / 3 skipped. Stated failures were pre-existing optional-dependency failures; no unrelated functionality was changed.

## Next step (after creator approves closing Milestone 1)

Milestone 2: OpenCV preprocessing and image-quality pipeline (in `backend/app/services/eyescan/preprocessing/`), or — once the creator provides Kaggle access and approves downloading — obtain APTOS 2019 and IDRiD, build the manifest and run `validate_dataset.py`.
