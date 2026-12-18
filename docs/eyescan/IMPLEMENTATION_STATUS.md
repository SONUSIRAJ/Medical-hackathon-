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
| 1 — Dataset registry, acquisition/licence docs, manifest structure, validation tools | **Done** (approved 19 Dec; "Approve M1, start Milestone 2") | Files created; tests run; no data downloaded |
| 2 — Image preprocessing & quality pipeline | **Done (this milestone)** | OpenCV/Pillow/NumPy package under `backend/app/services/eyescan/preprocessing/`; 36 new tests; no existing backend/frontend file changed |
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

## Milestone 2 — what was done

### Files created
- `backend/app/services/eyescan/__init__.py` — empty package marker (router comes in Milestone 6)
- `backend/app/services/eyescan/preprocessing/__init__.py` — public exports
- `backend/app/services/eyescan/preprocessing/config.py` — `PreprocessingConfig` with version `1.0.0`, thresholds, `config_hash()`, `enhanced()` preset
- `backend/app/services/eyescan/preprocessing/image_loader.py` — validated loading (bytes/path), typed `ImageLoadError` codes, EXIF orientation, RGBA/gray → RGB, 25 MB / format / 64 px gates
- `backend/app/services/eyescan/preprocessing/retinal_crop.py` — retinal-region detection (threshold, morphology, largest component, filled mask, bbox, area fraction, circularity, centre offset, `found=False` reason)
- `backend/app/services/eyescan/preprocessing/enhancement.py` — optional CLAHE and illumination normalisation (off by default)
- `backend/app/services/eyescan/preprocessing/image_quality.py` — 10 heuristic checks → `GOOD_QUALITY` / `RECAPTURE_REQUIRED` / `UNGRADABLE` with per-check values, thresholds, messages and reasons
- `backend/app/services/eyescan/preprocessing/transforms.py` — resize, pad-to-square, crop_square, float and ImageNet normalisation (NumPy/OpenCV)
- `backend/app/services/eyescan/preprocessing/pipeline.py` — `preprocess_image` orchestration, `PreprocessingResult` (`proceed_to_model` only for GOOD_QUALITY, config version/hash, step trace, JSON summary), comparison-visualisation writer
- `tests/test_eyescan_preprocessing.py` — 36 unit tests (loader edge cases, crop detection, quality outcomes, enhancement, transforms, pipeline determinism/visualisation)
- `docs/eyescan/IMAGE_PREPROCESSING.md` — pipeline, thresholds, version tracking, tests, limitations

### Files modified
- `docs/eyescan/IMPLEMENTATION_STATUS.md` — this status update

### Notes
- No change to `backend/app/main.py`, routers, SQLite schema, frontend or existing services; no new dependency (OpenCV/NumPy/Pillow already required since Milestone 1); no dataset downloaded; no model training.
- Thresholds are calibrated against synthetic test fixtures only (honest note in `IMAGE_PREPROCESSING.md`); review on real fundus images when datasets arrive.
- Quality is heuristic (Phase 4 optional learned quality classifier is not built — it needs labelled quality data, which is not invented).

## Test run results

Recorded on the `feature/eyescan` working tree (Python 3.12, fresh venv with `requirements.txt`; run with `PYTHONDONTWRITEBYTECODE=1`):

| Command | Result |
|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | **115 tests — OK (skipped=3)** — 65 original + 14 dataset-tool + 36 preprocessing tests (Milestone 2) |
| `node --test tests/test_frontend_modules.mjs` | 6/6 pass (unchanged) |

Baseline before the EyeScan work (same environment without opencv/rapidfuzz): 65 tests → 59 pass / 1 fail / 2 error / 3 skipped. Those 3 were pre-existing optional-dependency failures, fixed in Milestone 1 via `requirements.txt` with no unrelated functionality changed.

## Next step

Milestone 3: the five-class DR baseline model and evaluation (needs APTOS 2019 / IDRiD data obtained after creator approval and a Kaggle token via the secure card; local small experiments use Apple MPS; a cloud GPU is recommended for full training). Alternatively, once Kaggle access is provided, obtain APTOS 2019 / IDRiD, run `build_manifest.py` + `validate_dataset.py`, and re-check the Milestone 2 thresholds on real images.
