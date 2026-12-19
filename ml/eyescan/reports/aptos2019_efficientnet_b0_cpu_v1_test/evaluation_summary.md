# EyeScan evaluation report

Generated: 2026-12-19T07:45:19Z

## Provenance

| Field | Value |
|---|---|
| checkpoint | ml/eyescan/runs/aptos2019_efficientnet_b0_cpu_v1/best.pt |
| dataset | APTOS2019 |
| split | test |
| n_images | 550 |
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
| Accuracy | 0.804 (0.771–0.836) |
| Macro precision | 0.655 | |
| Macro recall (sensitivity) | 0.678 | |
| Macro F1 | 0.659 (0.602–0.712) |
| Weighted F1 | 0.805 | |
| Quadratic weighted kappa | 0.879 (0.846–0.907) |
| Macro AUROC (one-vs-rest) | 0.934 | |

## Referable DR block (grade >= 2, descriptive only)

| Metric | Value |
|---|---|
| Sensitivity | 0.830 |
| Specificity | 0.972 |
| PPV | 0.954 |
| NPV | 0.893 |
| Confusion counts (TP / FN / TN / FP) | 185 / 38 / 318 / 9 |

## Per-class performance

| Class | Support | Precision | Recall (sensitivity) | F1 | Specificity |
|---|---|---|---|---|---|
| No DR | 271 | 0.985 | 0.978 | 0.981 | 0.986 |
| Mild NPDR | 56 | 0.529 | 0.821 | 0.643 | 0.917 |
| Moderate NPDR | 153 | 0.756 | 0.627 | 0.686 | 0.922 |
| Severe NPDR | 28 | 0.407 | 0.393 | 0.400 | 0.969 |
| PDR | 42 | 0.600 | 0.571 | 0.585 | 0.969 |

## Confusion matrix (rows = true, columns = predicted)

| True \ Predicted | No DR | Mild NPDR | Moderate NPDR | Severe NPDR | PDR | Total |
|---|---|---|---|---|---|---|
| No DR | 265 | 6 | 0 | 0 | 0 | 271 |
| Mild NPDR | 1 | 46 | 8 | 0 | 1 | 56 |
| Moderate NPDR | 2 | 33 | 96 | 12 | 10 | 153 |
| Severe NPDR | 0 | 1 | 11 | 11 | 5 | 28 |
| PDR | 1 | 1 | 12 | 4 | 24 | 42 |

## Calibration

| Metric | Value |
|---|---|
| Expected calibration error (ECE) | 0.101 |
| Brier score (multi-class) | 0.303 |
| Reliability bins | 10 |

## Failure cases (first 20)

| Image | True grade | Predicted grade | Confidence |
|---|---|---|---|
| c9ea9d5eab65 | 3 (Severe NPDR) | 2 (Moderate NPDR) | 0.999 |
| a8b637abd96b | 0 (No DR) | 1 (Mild NPDR) | 0.998 |
| e2c3b037413b | 0 (No DR) | 1 (Mild NPDR) | 0.998 |
| a804cef3e51f | 2 (Moderate NPDR) | 1 (Mild NPDR) | 0.996 |
| b0cc9f8d06e4 | 2 (Moderate NPDR) | 1 (Mild NPDR) | 0.996 |
| bb5083fae98f | 3 (Severe NPDR) | 4 (PDR) | 0.995 |
| 4b1001050f1d | 2 (Moderate NPDR) | 1 (Mild NPDR) | 0.989 |
| 6061f5b7378d | 3 (Severe NPDR) | 2 (Moderate NPDR) | 0.981 |
| a86c6283fd78 | 2 (Moderate NPDR) | 1 (Mild NPDR) | 0.981 |
| b06dabab4f09 | 2 (Moderate NPDR) | 1 (Mild NPDR) | 0.980 |
| d144144a2f3f | 2 (Moderate NPDR) | 1 (Mild NPDR) | 0.980 |
| 6735931000ec | 3 (Severe NPDR) | 2 (Moderate NPDR) | 0.980 |
| d7e5fe5245e0 | 0 (No DR) | 1 (Mild NPDR) | 0.979 |
| 8114d6a160df | 1 (Mild NPDR) | 2 (Moderate NPDR) | 0.978 |
| 0ada12c0e78f | 4 (PDR) | 2 (Moderate NPDR) | 0.978 |
| 0cb14014117d | 3 (Severe NPDR) | 4 (PDR) | 0.974 |
| 4a44cc840ebe | 2 (Moderate NPDR) | 4 (PDR) | 0.974 |
| 6b128e648646 | 3 (Severe NPDR) | 2 (Moderate NPDR) | 0.966 |
| 7102f29e052e | 2 (Moderate NPDR) | 3 (Severe NPDR) | 0.964 |
| b96b518596b3 | 4 (PDR) | 3 (Severe NPDR) | 0.964 |

## Limitations and cautions

- Research prototype only: this model is not a clinically approved diagnostic system and must not be used for clinical decisions.
- Metrics are measured only on the dataset and split named above; they do not establish performance on other cameras, populations, or smartphone capture without a new validation study.
- Do not describe a hold-out test split as untouched if it was used for threshold selection or tuning.
- AUROC, sensitivity and specificity are reported only for the classes present in the evaluation set; missing classes are not estimated.
- A Grad-CAM heatmap (added later) is a visual explanation of model behaviour, not a lesion segmentation or clinical proof.
- The model was not evaluated on EyeScan smartphone captures; device-specific evaluation is a separate future step.
