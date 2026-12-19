# EyeScan evaluation report

Generated: 2026-12-19T07:46:16Z

## Provenance

| Field | Value |
|---|---|
| checkpoint | ml/eyescan/runs/aptos2019_efficientnet_b0_cpu_v1/best.pt |
| dataset | APTOS2019 |
| split | val |
| n_images | 468 |
| architecture | efficientnet_b0 |
| image_size | 224 |
| device | cpu |
| seed | 42 |
| bootstrap_samples | 1000 |
| source_manifest | ml/eyescan/datasets/dataset_manifest.csv |
| notes | Research prototype evaluation; no clinical validation. Metrics are reported for this split only. |

## Overall metrics

| Metric | Value | With 95% bootstrap CI |
|---|---|---|
| Accuracy | 0.835 (0.803–0.870) |
| Macro precision | 0.711 | |
| Macro recall (sensitivity) | 0.731 | |
| Macro F1 | 0.719 (0.663–0.769) |
| Weighted F1 | 0.837 | |
| Quadratic weighted kappa | 0.901 (0.870–0.927) |
| Macro AUROC (one-vs-rest) | 0.946 | |

## Referable DR block (grade >= 2, descriptive only)

| Metric | Value |
|---|---|
| Sensitivity | 0.889 |
| Specificity | 0.968 |
| PPV | 0.949 |
| NPV | 0.928 |
| Confusion counts (TP / FN / TN / FP) | 169 / 21 / 269 / 9 |

## Per-class performance

| Class | Support | Precision | Recall (sensitivity) | F1 | Specificity |
|---|---|---|---|---|---|
| No DR | 231 | 0.966 | 0.978 | 0.972 | 0.966 |
| Mild NPDR | 47 | 0.607 | 0.723 | 0.660 | 0.948 |
| Moderate NPDR | 129 | 0.823 | 0.721 | 0.769 | 0.941 |
| Severe NPDR | 26 | 0.536 | 0.577 | 0.556 | 0.971 |
| PDR | 35 | 0.622 | 0.657 | 0.639 | 0.968 |

## Confusion matrix (rows = true, columns = predicted)

| True \ Predicted | No DR | Mild NPDR | Moderate NPDR | Severe NPDR | PDR | Total |
|---|---|---|---|---|---|---|
| No DR | 226 | 5 | 0 | 0 | 0 | 231 |
| Mild NPDR | 4 | 34 | 8 | 0 | 1 | 47 |
| Moderate NPDR | 4 | 15 | 93 | 8 | 9 | 129 |
| Severe NPDR | 0 | 0 | 7 | 15 | 4 | 26 |
| PDR | 0 | 2 | 5 | 5 | 23 | 35 |

## Calibration

| Metric | Value |
|---|---|
| Expected calibration error (ECE) | 0.087 |
| Brier score (multi-class) | 0.270 |
| Reliability bins | 10 |

## Failure cases (first 20)

| Image | True grade | Predicted grade | Confidence |
|---|---|---|---|
| 6f4719c6bb4b | 4 (PDR) | 3 (Severe NPDR) | 0.999 |
| 314862758acf | 2 (Moderate NPDR) | 1 (Mild NPDR) | 0.998 |
| 9cc6b1f9bcbd | 4 (PDR) | 3 (Severe NPDR) | 0.998 |
| 272d9c043c81 | 2 (Moderate NPDR) | 3 (Severe NPDR) | 0.998 |
| cf0824f53dd9 | 2 (Moderate NPDR) | 1 (Mild NPDR) | 0.998 |
| 253e96488cfb | 0 (No DR) | 1 (Mild NPDR) | 0.997 |
| c7c0470bcf87 | 2 (Moderate NPDR) | 3 (Severe NPDR) | 0.996 |
| 1c4d87baaffc | 2 (Moderate NPDR) | 1 (Mild NPDR) | 0.995 |
| 3a1d3ce00f0c | 2 (Moderate NPDR) | 1 (Mild NPDR) | 0.992 |
| a19507501b40 | 2 (Moderate NPDR) | 1 (Mild NPDR) | 0.992 |
| bdff5d8bddf8 | 4 (PDR) | 2 (Moderate NPDR) | 0.987 |
| 16ce555748d8 | 4 (PDR) | 3 (Severe NPDR) | 0.987 |
| a443c4fd489c | 1 (Mild NPDR) | 0 (No DR) | 0.981 |
| 1269ab57c2e6 | 2 (Moderate NPDR) | 1 (Mild NPDR) | 0.978 |
| 23fca0693e2a | 2 (Moderate NPDR) | 4 (PDR) | 0.978 |
| 8ff863f8874f | 1 (Mild NPDR) | 2 (Moderate NPDR) | 0.975 |
| 383e72af1955 | 3 (Severe NPDR) | 2 (Moderate NPDR) | 0.974 |
| 4ce74e5eb51d | 2 (Moderate NPDR) | 4 (PDR) | 0.970 |
| c68dfa021d62 | 2 (Moderate NPDR) | 4 (PDR) | 0.970 |
| 7ae69d22075a | 1 (Mild NPDR) | 0 (No DR) | 0.955 |

## Limitations and cautions

- Research prototype only: this model is not a clinically approved diagnostic system and must not be used for clinical decisions.
- Metrics are measured only on the dataset and split named above; they do not establish performance on other cameras, populations, or smartphone capture without a new validation study.
- Do not describe a hold-out test split as untouched if it was used for threshold selection or tuning.
- AUROC, sensitivity and specificity are reported only for the classes present in the evaluation set; missing classes are not estimated.
- A Grad-CAM heatmap (added later) is a visual explanation of model behaviour, not a lesion segmentation or clinical proof.
- The model was not evaluated on EyeScan smartphone captures; device-specific evaluation is a separate future step.
