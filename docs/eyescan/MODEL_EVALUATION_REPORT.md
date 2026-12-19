# EyeScan — model evaluation report

**Milestone 4 update (19 December 2026).** Evaluation code: `ml/eyescan/evaluation/` + `ml/eyescan/training/evaluate.py`. Tests: `tests/test_eyescan_training_eval.py` (27 tests, synthetic fixtures except the smoke run).

> **Research prototype only — not a clinically validated system, not a medical device.** Every number below was produced on the public APTOS 2019 training partition, on a single CPU run with default settings at 224 px. Nothing here establishes performance on other cameras, populations, or smartphone captures.

## Status: FIRST REAL BASELINE TRAINED AND EVALUATED ON APTOS 2019

- **APTOS 2019 acquired** (19 Dec 2026, Kaggle API with the creator's competition access): 3,662 labelled images (`train_images/`, `train.csv`, `id_code` / `diagnosis`), all five ICDR grades.
- **Manifest built and validated**: 3,662 rows, 0 missing files, 0 errors, 0 skipped label rows; 123 `duplicate_hash_within_partition` warnings (251 images share content with at least one other image) — see `ml/eyescan/datasets/evaluation/APTOS2019_validation.json`.
- **Split** (`ml/eyescan/datasets/manifests/APTOS2019_splits.csv`, seed 42, no patient ids in APTOS): stratified 3-way split of the labelled pool — **2,644 train / 468 val / 550 test**. Exact duplicate images (sha256) are forced into the same split (128 duplicate groups merged), so no image appears in two splits. The 550-image **test split was not used for training, early stopping or any decision**.
- **Model trained**: EfficientNet-B0 (torchvision ImageNet weights), 224 px, weighted cross-entropy (inverse-frequency class weights), AdamW lr 3e-4 / wd 1e-4, cosine schedule, 10 epochs, batch 32, seed 42, CPU (4 vCPU; no GPU/MPS in the sandbox), best epoch by validation macro-F1 = 9.
- **Held-out test evaluation (550 images, first and only evaluation of this checkpoint on test)**: accuracy **0.804** (95% CI 0.771–0.836), macro F1 **0.659** (0.602–0.712), weighted F1 **0.805**, quadratic weighted kappa **0.879** (0.846–0.907), macro AUROC (OvR) **0.934**.

### Required experiments — status

| Experiment (master prompt Phase 6) | Status | Notes |
|---|---|---|
| A. Internal held-out test evaluation | **Done** | 550-image held-out test split of APTOS 2019; results below |
| B. Cross-dataset generalisation (e.g. APTOS-trained → IDRiD / Messidor-2) | **Pending — external dataset not obtained** | Needs IDRiD (IEEE DataPort, CC BY 4.0) or Messidor-2 (ADCIS form); code path: `evaluate.py` with a manifest for the external dataset |
| C. Image-quality subgroup evaluation | **Pending** | Milestone 2 quality outcomes exist per image; subgroup analysis not run yet |
| D. Performance comparison across imaging sources | **Pending** | Depends on experiment B (multiple camera sources) |
| E. Robustness to lighting, resolution, colour variation | **Pending** | Planned perturbation runs on the held-out split only |
| F. Device-specific evaluation on our own camera images | **Pending** | Requires EyeScan module captures — none exist yet |

## A. Internal held-out test evaluation — APTOS 2019 (550 images)

Provenance (from `metrics.json` `meta`): checkpoint `ml/eyescan/runs/aptos2019_efficientnet_b0_cpu_v1/best.pt` (epoch 9), dataset APTOS2019, split `test`, n = 550, architecture `efficientnet_b0`, image size 224, device cpu, seed 42, 1,000 bootstrap resamples (percentile 95% CI), preprocessing hash `be66b8b6…` (Milestone 2 `default` preset, no CLAHE / illumination normalisation). Outputs: `ml/eyescan/reports/aptos2019_efficientnet_b0_cpu_v1_test/` (`metrics.json`, `evaluation_summary.md`, `confusion_matrix.png`).

### Overall metrics

| Metric | Value | 95% bootstrap CI |
|---|---|---|
| Accuracy | 0.804 | 0.771–0.836 |
| Macro precision | 0.655 | — |
| Macro recall (sensitivity) | 0.678 | — |
| Macro F1 | 0.659 | 0.602–0.712 |
| Weighted F1 | 0.805 | — |
| Quadratic weighted kappa (QWK) | 0.879 | 0.846–0.907 |
| Macro AUROC (one-vs-rest) | 0.934 | — |

### Per-class performance (test split)

| Class | Support | Precision | Recall (sensitivity) | F1 | Specificity |
|---|---|---|---|---|---|
| No DR (0) | 271 | 0.985 | 0.978 | 0.981 | 0.986 |
| Mild NPDR (1) | 56 | 0.529 | 0.821 | 0.643 | 0.917 |
| Moderate NPDR (2) | 153 | 0.756 | 0.627 | 0.686 | 0.922 |
| Severe NPDR (3) | 28 | 0.407 | 0.393 | 0.400 | 0.969 |
| PDR (4) | 42 | 0.600 | 0.571 | 0.585 | 0.969 |

### Confusion matrix (rows = true, columns = predicted)

| True \ Predicted | No DR | Mild NPDR | Moderate NPDR | Severe NPDR | PDR | Total |
|---|---|---|---|---|---|---|
| No DR | 265 | 6 | 0 | 0 | 0 | 271 |
| Mild NPDR | 1 | 46 | 8 | 0 | 1 | 56 |
| Moderate NPDR | 2 | 33 | 96 | 12 | 10 | 153 |
| Severe NPDR | 0 | 1 | 11 | 11 | 5 | 28 |
| PDR | 1 | 1 | 12 | 4 | 24 | 42 |

### Descriptive referable-DR block (grade ≥ 2; **not a regulated endpoint**)

| Metric | Value |
|---|---|
| Sensitivity | 0.830 |
| Specificity | 0.972 |
| PPV | 0.954 |
| NPV | 0.893 |
| TP / FN / TN / FP | 185 / 38 / 318 / 9 |

This block converts the five-class output into referable vs not-referable *after the fact* for description only. No threshold was tuned on the test split.

### Calibration

| Metric | Value |
|---|---|
| Expected calibration error, 10 bins (top label) | 0.101 |
| Multi-class Brier score | 0.303 |

### Validation split (468 images) — for reference only

The validation split was used to choose the best epoch (9) by macro-F1, so its numbers are an optimistic selection score, not a held-out result: accuracy 0.835 (0.803–0.870), macro F1 0.719 (0.663–0.769), QWK 0.901 (0.870–0.927), macro AUROC 0.946; referable-DR sensitivity 0.889 / specificity 0.968. Outputs: `ml/eyescan/reports/aptos2019_efficientnet_b0_cpu_v1_val/`.

### Failure cases

The largest errors are grade-boundary confusions and overconfident mistakes (first 20 listed in `evaluation_summary.md`): Mild↔Moderate NPDR (e.g. Moderate predicted Mild at 0.98–0.996 confidence), Severe↔PDR swaps, and a few No DR → Mild calls at ~0.98 confidence. The confusion pattern matches the class imbalance and the thin Severe NPDR class (28 images in test). The model is also visibly overfitting: training loss fell to 0.169 by epoch 10 while validation loss stayed around 1.0 — a clear signal that a regularised or longer/more diverse training run (or stronger augmentation) is the next training-side improvement.

### Training run facts (for reproducibility)

- Command: `python ml/eyescan/training/train_dr.py --manifest ml/eyescan/datasets/dataset_manifest.csv --dataset APTOS2019 --split-csv ml/eyescan/datasets/manifests/APTOS2019_splits.csv --arch efficientnet_b0 --image-size 224 --batch-size 32 --epochs 10 --early-stopping-patience 3 --loss weighted_ce --seed 42 --device cpu --num-workers 2 --cache-dir ml/eyescan/datasets/processed/APTOS2019_224 --output-dir ml/eyescan/runs/aptos2019_efficientnet_b0_cpu_v1`
- Run metadata (`config.json`): torch 2.16.0+cpu, torchvision 0.29.2+cpu, 4,013,953 parameters, class weights `[0.406, 1.981, 0.738, 3.804, 2.426]`, preprocessing hash `be66b8b6e4eea9f98659c0671446ddfc91c279dd78001af026158df95ddd3f40`.
- Environment note: the documented default image size is 384 px and 20 epochs (cloud GPU). This sandbox is CPU-only (4 vCPU, 7 GB RAM), so the first run used 224 px / 10 epochs; epoch time ≈ 141 s with the precomputed preprocessing cache (`build_cache.py`: 3662 images in 334 s, 530 MB). Processing time does not change the pipeline itself — the same `preprocess_image` output is cached as uint8 arrays (verified identical by unit test).
- The exported model card/weights are in the git-ignored `ml/eyescan/models/diabetic_retinopathy/v1/` (`dr_efficientnet_b0.pt`, `model_card.json`); weights are never committed.

## Evaluation discipline followed

1. The split CSV is the single record of the split; the 550-image test split was created before training and not read until the final evaluation.
2. Early stopping / checkpoint selection was on the validation split only (macro-F1, best epoch 9). `evaluate.py` ran once for test.
3. Provenance (`checkpoint`, `dataset`, `split`, `n`, architecture, image size, device, seed, bootstrap samples, manifest, preprocessing hash) is stored in `metrics.json` `meta`.
4. Metrics are reported overall and per class; missing classes would be reported, not inferred.
5. Cross-dataset and perturbation experiments remain pending — see the table above.

## Standard limitations (apply to every report in this file)

- Research prototype only; not clinically approved; not a medical device; no clinical decision should rely on it.
- Trained and evaluated on **one public dataset** (APTOS 2019 training partition), one run, one seed. APTOS has **no patient identifiers** (patient-level leakage cannot be excluded) and contains **exact duplicate images** (251 images in 123 duplicate groups); duplicates were kept in one split, patients could not be.
- Image acquisition in APTOS differs from a smartphone capture (different cameras, dilation, field of view, compression); the documented preprocessing and quality checks exist but have not been validated on EyeScan device images.
- Severe NPDR is underrepresented (test n = 28) and has the weakest performance (F1 0.400).
- The model overfits by epoch 10 (train loss 0.17 vs val loss ~1.0) and calibration is moderate (ECE 0.101).
- A Grad-CAM heatmap (Milestone 5) is a visual explanation of model behaviour, not a lesion segmentation or clinical proof.
- No published accuracy from other studies (EyeArt, AEYE-DS, Medios, etc.) is copied here as an EyeScan result.

## Honest blockers

- **Cross-dataset generalisation (experiment B) is blocked on data**: IDRiD (IEEE DataPort, CC BY 4.0; creator account/acceptance) or Messidor-2 (ADCIS request form from the creator's institution). DeepDRiD is GitHub/Mendeley (CC BY-SA 4.0, includes quality annotations) and also not downloaded.
- Experiments C–F need either external data (C–E) or real EyeScan device captures (F); none exist yet.
- A full-sized run at the documented 384 px / 20 epochs needs a GPU (MPS locally on the creator's Mac, or a cloud GPU instance) — the current result is a CPU-feasible baseline, not the final model.
