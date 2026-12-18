# EyeScan — model evaluation report

**Milestone 3 status report.** Evaluation code: `ml/eyescan/evaluation/` + `ml/eyescan/training/evaluate.py`. Tests: `tests/test_eyescan_training_eval.py` (23 tests, synthetic fixtures).

## Status: NOT YET EVALUATED — no model exists on real data

- **No dataset has been obtained** (APTOS 2019 / IDRiD / DeepDRiD / EyePACS / Messidor-2 all `not_downloaded`), so **no model has been trained** and **no performance metric exists for any EyeScan model**.
- The evaluation library and CLI are implemented and verified on synthetic unit-test inputs (correctness of the metric functions, calibration maths, report generation, and a one-epoch CPU smoke run on tiny synthetic fixtures). Those smoke numbers are *test fixtures*, not performance results for this project, and are not reported here.
- **No numbers from published papers (EyeArt, AEYE-DS, Medios, or any other study) are copied here as EyeScan results.** None is estimated.

### Required experiments — status

| Experiment (master prompt Phase 6) | Status | Notes |
|---|---|---|
| A. Internal held-out test evaluation | **Pending — no dataset obtained** | Will run `evaluate.py --split test` on the split CSV from `splits.py` |
| B. Cross-dataset generalisation (e.g. APTOS-trained → IDRiD / Messidor-2) | **Pending** | Separate `evaluate.py` run per external dataset after datasets exist |
| C. Image-quality subgroup evaluation | **Pending** | Needs graded images + quality judgments; quality scores from the Milestone 2 heuristics and the DeepDRiD quality labels can be used when available |
| D. Performance comparison across imaging sources | **Pending** | Depends on datasets from multiple cameras (APTOS vs IDRiD vs DeepDRiD) |
| E. Robustness to lighting, resolution, colour variation | **Pending** | Planned perturbation runs on the held-out split (not on training data) |
| F. Device-specific evaluation on our own camera images | **Pending** | Requires EyeScan module captures — none exist yet |

## What the evaluation tooling computes (when a checkpoint exists)

`ml/eyescan/training/evaluate.py` loads a trained checkpoint, runs inference on the named manifest split (through the same preprocessing pipeline recorded in the checkpoint), and writes:

- `metrics.json` — full payload
- `evaluation_summary.md` — the Markdown report (tables + limitations)
- `confusion_matrix.png` — 5×5 confusion-matrix figure (rows = true, columns = predicted)

Metrics (per `ml/eyescan/evaluation/metrics.py`):

- accuracy; macro precision / recall / F1; weighted F1; per-class precision, recall (sensitivity), F1, specificity and support;
- 5×5 confusion matrix;
- **quadratic weighted kappa** (QWK);
- macro one-vs-rest **AUROC** (and per-class AUROC) when all classes are present;
- descriptive **referable-DR block** (grade ≥ 2): sensitivity, specificity, PPV, NPV, TP/FN/TN/FP — a descriptive add-on, not a regulated endpoint;
- **95% bootstrap confidence intervals** (1000 resamples, seed 42 by default) for accuracy, macro F1, QWK, referable sensitivity and specificity (percentile method);
- **calibration**: top-label expected calibration error (10 bins), multi-class Brier score, reliability curve (`ml/eyescan/evaluation/calibration.py` also has a temperature-scaling fit, not yet applied by the CLI);
- **failure cases**: top misclassified images (by confidence) with image id, true/predicted grade and confidence;
- **warnings**: small sample size, classes absent from the split, AUROC not computable.

The report renderer always appends standard limitations (research prototype, no clinical validation, not validated on other cameras/populations/smartphone capture, no threshold tuning on the reported split, Grad-CAM is not lesion segmentation).

## Evaluation discipline (what the code and processes require)

1. The split CSV produced by `ml/eyescan/training/splits.py` is the single record of the split; official test partitions are never used for training or model selection.
2. Early stopping / checkpoint selection is on the validation split only (macro-F1 in `train_dr.py`). The test split is evaluated once per final checkpoint in `evaluate.py`; it is not used to tune thresholds or pick epochs. Do not report an external test set as untouched if it was used for tuning.
3. Each evaluation records checkpoint path, dataset, split, n images, architecture, image size, device, seed, bootstrap sample count, manifest path and timestamp in `meta`; results are traceable to the preprocessing config/hash stored inside the checkpoint.
4. Metrics are reported both overall and per class; class absence is reported, not inferred.
5. `MODEL_TRAINING_GUIDE.md` holds the baseline recipe any new approach must be compared against on the same splits.

## What a future report will look like

Each filled report will state the dataset + split, n, label distribution, the metrics above with confidence intervals, per-class table, confusion matrix, calibration and a list of failure cases, with the standard limitations. It will not claim clinical validation, FDA/CE/CDSCO approval, or that a model trained on public datasets is validated on iPhone 15 Pro Max / Samsung Galaxy A55 captures.

## Honest blockers (same as the training guide)

- Dataset access is not set up: APTOS 2019 and IDRiD need the creator's Kaggle account/rules acceptance (API token via secure card) and an IEEE DataPort download for IDRiD, with storage verified before download.
- Only after data is obtained, manifest validated, split built and a GPU/MPS training run completes can genuine internal and cross-dataset metrics be measured and written into this file.
