# EyeScan — implementation status

**Branch:** `feature/eyescan` (created from `origin/PranavV1` at `257afec`; `main` and `PranavV1` untouched)
**Last updated:** 19 December 2026 (Milestone 3 code + first APTOS 2019 baseline trained and evaluated)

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
| 2 — Image preprocessing & quality pipeline | **Done** (approved 19 Dec; "Approve M2, start Milestone 3") | OpenCV/Pillow/NumPy package under `backend/app/services/eyescan/preprocessing/`; 36 new tests; no existing backend/frontend file changed |
| 3 — Five-class DR baseline model | **Done — first real baseline trained on APTOS 2019** | `ml/eyescan/training/` + `ml/eyescan/evaluation/` code + APTOS 2019 obtained (19 Dec 2026) + EfficientNet-B0 trained on CPU (224 px, 10 epochs, best epoch 9) |
| 4 — Model evaluation | **Internal held-out test done; cross-dataset pending** | 550-image held-out APTOS test: accuracy 0.804, macro F1 0.659, QWK 0.879 (see `MODEL_EVALUATION_REPORT.md`); cross-dataset needs IDRiD/Messidor-2 |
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

## Milestone 3 — what was done

### Files created
- `ml/__init__.py`, `ml/eyescan/__init__.py`, `ml/eyescan/training/__init__.py` — package markers so training/evaluation can be imported as `ml.eyescan.*` from the repo root
- `ml/eyescan/training/inspect_dataset.py` — manifest summary CLI (counts by dataset/partition/label; JSON option)
- `ml/eyescan/training/splits.py` — deterministic patient-grouped, label-stratified train/val split builder + CLI; preserves official test/val partitions; writes the split CSV
- `ml/eyescan/training/dataset.py` — `ManifestRetinalDataset` (reads manifest rows, Milestone 2 preprocessing, ImageNet-normalised tensors, seeded deterministic augmentation for train only); `rows_for_split`
- `ml/eyescan/training/models.py` — `build_model` (EfficientNet-B0 baseline, ResNet-50 optional), `select_device` (auto: cuda → mps → cpu), parameter count, checkpoint save/load
- `ml/eyescan/training/losses.py` — inverse-frequency class weights, weighted cross-entropy, focal loss
- `ml/eyescan/training/train_dr.py` — reproducible training CLI: seeds, config.json (versions, args, preprocessing hash, class weights), per-epoch history, early stopping on validation macro-F1, best checkpoint + best metrics
- `ml/eyescan/training/evaluate.py` — evaluation CLI: metrics + bootstrap CIs, calibration, confusion-matrix figure, failure cases, JSON + Markdown report
- `ml/eyescan/training/export_model.py` — copies checkpoint + model card into git-ignored `ml/eyescan/models/diabetic_retinopathy/<version>/`
- `ml/eyescan/evaluation/__init__.py`
- `ml/eyescan/evaluation/metrics.py` — accuracy, macro/weighted precision/recall/F1, per-class metrics, confusion matrix, sensitivity/specificity, referable-DR block, macro/per-class AUROC, quadratic weighted kappa, bootstrap confidence intervals
- `ml/eyescan/evaluation/calibration.py` — ECE, Brier score, reliability curve, temperature scaling fit/apply
- `ml/eyescan/evaluation/confusion_matrix.py` — confusion-matrix Markdown table and PNG figure writer
- `ml/eyescan/evaluation/evaluation_report.py` — JSON + Markdown report writer with provenance, per-class table, confusion matrix, calibration, failure cases, limitations
- `tests/test_eyescan_training_eval.py` — 23 tests (splits, dataset, model forward, losses, metrics, calibration, report, tiny CPU train→evaluate→export smoke test)
- `docs/eyescan/MODEL_TRAINING_GUIDE.md` — baseline recipe, commands, MPS vs cloud GPU, reproducibility rules
- `docs/eyescan/MODEL_EVALUATION_REPORT.md` — evaluation protocol + honest status: **no metrics exist yet**

### Files modified
- `docs/eyescan/IMPLEMENTATION_STATUS.md` — this update

### Notes
- No existing backend/frontend file, router, SQLite schema or runtime requirement was changed; training-only libraries (torch, torchvision, scikit-learn, pandas, matplotlib, tqdm) were installed only in the temporary test venv; `ml/eyescan/requirements-ml.txt` already lists them.
- **No dataset downloaded and no real model trained** — blocked on APTOS/IDRiD access (Kaggle account + rules + API token via secure card; IEEE DataPort for IDRiD). No metrics were invented or copied.
- Smoke runs used tiny synthetic fixtures on CPU with `--no-pretrained` (no network download of weights).

## Milestone 4 — first real baseline on APTOS 2019 (19 Dec 2026)

### Dataset and split
- APTOS 2019 obtained via the Kaggle API with the creator's competition access (secure-input token, not stored). Only the labelled training partition was fetched (`train_images/` 3,662 PNG, 8.6 GB + `train.csv`) because the full 10.2 GB archive did not fit beside an unpack on the sandbox's 15 GB free disk. Details: `docs/eyescan/DATASET_ACQUISITION.md` §6.
- Manifest rebuilt: 3,662 rows, 0 skipped, 0 errors; validation: `ok: true`, 0 missing, 123 duplicate-sha256 warnings (251 images; known APTOS duplicates) → `ml/eyescan/datasets/evaluation/APTOS2019_validation.json`.
- Split (`ml/eyescan/datasets/manifests/APTOS2019_splits.csv`, seed 42, val 0.15, test 0.15): **2,644 train / 468 val / 550 held-out test**; duplicate-hash groups merged (128) so no duplicate spans splits. No patient ids exist in APTOS (limitation).

### Code additions / changes (this update)
- `ml/eyescan/training/splits.py` — added optional `--test-fraction` (held-out test from the train pool) and sha256 duplicate-hash grouping so exact duplicates never straddle splits; majority-vote label for merged groups.
- `ml/eyescan/training/dataset.py` — optional `cache_dir` for preprocessed `.npz` entries (falls back to the live pipeline for missing/corrupt entries; verified byte-identical output by test).
- `ml/eyescan/training/build_cache.py` — new CLI that precomputes the deterministic Milestone 2 preprocessing output once (multiprocess; APTOS 224 px: 3,662 images in 334 s, 530 MB; git-ignored).
- `ml/eyescan/training/train_dr.py`, `evaluate.py` — `--cache-dir` flag passed to the dataset.
- `.gitignore` — added `ml/eyescan/runs/` (checkpoints/config/history stay out of git).
- `tests/test_eyescan_training_eval.py` — 4 new tests (duplicate-safe split, 3-way split, cache round-trip, `build_cache` CLI) → **27 tests** in this file.
- Docs updated: `MODEL_EVALUATION_REPORT.md` (real results), `MODEL_TRAINING_GUIDE.md` (actual run + cache step), `DATASET_ACQUISITION.md` (§6 acquisition log), `dataset_registry.md`, `licence_and_provenance.md`.

### Training run (CPU-only sandbox, 4 vCPU, 7 GB RAM)
- EfficientNet-B0, ImageNet weights, 224 px, batch 32, weighted CE (class weights `[0.406, 1.981, 0.738, 3.804, 2.426]`), AdamW lr 3e-4 wd 1e-4, cosine, 10 epochs, seed 42, ~141 s/epoch, best epoch 9 (val macro-F1 0.719). Run dir `ml/eyescan/runs/aptos2019_efficientnet_b0_cpu_v1/` (git-ignored); exported model card `ml/eyescan/models/diabetic_retinopathy/v1/` (git-ignored).
- Note: 224 px / 10 epochs instead of the documented default 384 px / 20 epochs because no GPU is available in the sandbox (documented deviation).

### Held-out test results (550 images, single evaluation)
| Metric | Value | 95% bootstrap CI |
|---|---|---|
| Accuracy | 0.804 | 0.771–0.836 |
| Macro F1 | 0.659 | 0.602–0.712 |
| Weighted F1 | 0.805 | — |
| Quadratic weighted kappa | 0.879 | 0.846–0.907 |
| Macro AUROC (OvR) | 0.934 | — |
| Referable DR (≥2) sensitivity / specificity | 0.830 / 0.972 | — |
| ECE / Brier | 0.101 / 0.303 | — |

Per-class and confusion-matrix tables, failure cases and limitations: `MODEL_EVALUATION_REPORT.md`; report files in `ml/eyescan/reports/aptos2019_efficientnet_b0_cpu_v1_test/` (`metrics.json`, `evaluation_summary.md`, `confusion_matrix.png`); validation-split reference run in `..._val/`.

### What is still not done
- Cross-dataset evaluation (IDRiD, Messidor-2), quality-subgroup analysis, robustness perturbations, device-specific captures — all pending (see experiment table in `MODEL_EVALUATION_REPORT.md`).
- A larger GPU run at 384 px / 20 epochs (MPS or cloud) and regularisation to address the clear overfitting (train loss 0.169 vs val loss ~1.0 at epoch 10).

## Test run results

Recorded on the `feature/eyescan` working tree (Python 3.12, fresh venv with `requirements.txt`; run with `PYTHONDONTWRITEBYTECODE=1`):

| Command | Result |
|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | **142 tests — OK (skipped=3)** — 65 original + 14 dataset-tool + 36 preprocessing + 27 training/evaluation tests |
| `node --test tests/test_frontend_modules.mjs` | 6/6 pass (unchanged) |

Baseline before the EyeScan work (same environment without opencv/rapidfuzz): 65 tests → 59 pass / 1 fail / 2 error / 3 skipped. Those 3 were pre-existing optional-dependency failures, fixed in Milestone 1 via `requirements.txt` with no unrelated functionality changed.

## Next step

The first baseline exists and is evaluated on a held-out APTOS 2019 test split. Next options: (a) obtain IDRiD (IEEE DataPort, CC BY 4.0) or Messidor-2 (ADCIS form) for the cross-dataset experiment; (b) a GPU run at 384 px / 20 epochs with stronger regularisation; (c) Milestone 5 — Grad-CAM visual explanation and uncertainty estimation (code can be built and tested without new data; it needs a checkpoint, which now exists).
