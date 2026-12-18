"""Evaluation report writer (JSON + Markdown) for EyeScan."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from .confusion_matrix import CLASS_NAMES, confusion_matrix_markdown

STANDARD_LIMITATIONS = [
    "Research prototype only: this model is not a clinically approved diagnostic system and must not be used for clinical decisions.",
    "Metrics are measured only on the dataset and split named above; they do not establish performance on other cameras, populations, or smartphone capture without a new validation study.",
    "Do not describe a hold-out test split as untouched if it was used for threshold selection or tuning.",
    "AUROC, sensitivity and specificity are reported only for the classes present in the evaluation set; missing classes are not estimated.",
    "A Grad-CAM heatmap (added later) is a visual explanation of model behaviour, not a lesion segmentation or clinical proof.",
    "The model was not evaluated on EyeScan smartphone captures; device-specific evaluation is a separate future step.",
]


def _fmt(value: Optional[float], digits: int = 3) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, (int,)):
        return str(value)
    return f"{float(value):.{digits}f}"


def _ci_cell(ci: Optional[Dict[str, Dict[str, float]]], key: str) -> str:
    if not ci or key not in ci:
        return ""
    item = ci[key]
    return f"{_fmt(item.get('point'))} ({_fmt(item.get('lower'))}–{_fmt(item.get('upper'))})"


def render_markdown_report(
    *,
    meta: Optional[Dict[str, object]] = None,
    metrics: Dict[str, object],
    confidence_intervals: Optional[Dict[str, Dict[str, float]]] = None,
    calibration: Optional[Dict[str, object]] = None,
    failure_cases: Optional[List[Dict[str, object]]] = None,
    warnings: Optional[List[str]] = None,
    class_names: Sequence[str] = CLASS_NAMES,
) -> str:
    meta = meta or {}
    warnings = warnings or []
    failure_cases = failure_cases or []
    lines: List[str] = ["# EyeScan evaluation report", ""]
    lines.append(f"Generated: {meta.get('generated_at') or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")
    lines.append("")

    lines += ["## Provenance", "", "| Field | Value |", "|---|---|"]
    for key in (
        "checkpoint",
        "dataset",
        "split",
        "n_images",
        "architecture",
        "image_size",
        "device",
        "seed",
        "bootstrap_samples",
        "source_manifest",
        "notes",
    ):
        if key in meta and meta[key] is not None:
            lines.append(f"| {key} | {meta[key]} |")
    lines.append("")

    lines += ["## Overall metrics", ""]
    lines.append("| Metric | Value |" + (" With 95% bootstrap CI |" if confidence_intervals else ""))
    lines.append("|---|---|" + ("---|" if confidence_intervals else ""))
    overall = [
        ("Accuracy", metrics.get("accuracy"), "accuracy"),
        ("Macro precision", metrics.get("macro_precision"), None),
        ("Macro recall (sensitivity)", metrics.get("macro_recall"), None),
        ("Macro F1", metrics.get("macro_f1"), "macro_f1"),
        ("Weighted F1", metrics.get("weighted_f1"), None),
        ("Quadratic weighted kappa", metrics.get("quadratic_weighted_kappa"), "quadratic_weighted_kappa"),
        ("Macro AUROC (one-vs-rest)", metrics.get("macro_auroc_ovr"), None),
    ]
    for label, value, ci_key in overall:
        if confidence_intervals and ci_key and ci_key in confidence_intervals:
            lines.append(f"| {label} | {_ci_cell(confidence_intervals, ci_key)} |")
        else:
            extra = " |" if confidence_intervals else ""
            lines.append(f"| {label} | {_fmt(value)} |{extra}")
    lines.append("")

    referable = metrics.get("referable_dr") or {}
    if referable:
        lines += [
            "## Referable DR block (grade >= 2, descriptive only)",
            "",
            "| Metric | Value |",
            "|---|---|",
            f"| Sensitivity | {_fmt(referable.get('sensitivity'))} |",
            f"| Specificity | {_fmt(referable.get('specificity'))} |",
            f"| PPV | {_fmt(referable.get('ppv'))} |",
            f"| NPV | {_fmt(referable.get('npv'))} |",
            f"| Confusion counts (TP / FN / TN / FP) | {referable.get('tp')} / {referable.get('fn')} / {referable.get('tn')} / {referable.get('fp')} |",
            "",
        ]

    per_class = metrics.get("per_class") or []
    if per_class:
        lines += [
            "## Per-class performance",
            "",
            "| Class | Support | Precision | Recall (sensitivity) | F1 | Specificity |",
            "|---|---|---|---|---|---|",
        ]
        for row in per_class:
            lines.append(
                f"| {row.get('class_name')} | {row.get('support')} | {_fmt(row.get('precision'))} | "
                f"{_fmt(row.get('recall_sensitivity'))} | {_fmt(row.get('f1'))} | {_fmt(row.get('specificity'))} |"
            )
        lines.append("")

    cm = metrics.get("confusion_matrix")
    if cm is not None:
        lines += ["## Confusion matrix (rows = true, columns = predicted)", "", confusion_matrix_markdown(cm, class_names), ""]

    if calibration:
        lines += [
            "## Calibration",
            "",
            "| Metric | Value |",
            "|---|---|",
            f"| Expected calibration error (ECE) | {_fmt(calibration.get('expected_calibration_error'))} |",
            f"| Brier score (multi-class) | {_fmt(calibration.get('brier_score'))} |",
            f"| Reliability bins | {calibration.get('n_bins')} |",
            "",
        ]

    if failure_cases:
        lines += [
            f"## Failure cases (first {len(failure_cases)})",
            "",
            "| Image | True grade | Predicted grade | Confidence |",
            "|---|---|---|---|",
        ]
        for item in failure_cases:
            lines.append(
                f"| {item.get('image_id')} | {item.get('true_label')} ({item.get('true_name', '')}) | "
                f"{item.get('pred_label')} ({item.get('pred_name', '')}) | {_fmt(item.get('confidence'))} |"
            )
        lines.append("")

    lines += ["## Limitations and cautions", ""]
    lines += [f"- {item}" for item in (warnings + STANDARD_LIMITATIONS)]
    lines.append("")
    return "\n".join(lines)


def write_evaluation_outputs(
    out_dir: str | Path,
    *,
    meta: Optional[Dict[str, object]],
    metrics: Dict[str, object],
    confidence_intervals: Optional[Dict[str, Dict[str, float]]] = None,
    calibration: Optional[Dict[str, object]] = None,
    failure_cases: Optional[List[Dict[str, object]]] = None,
    warnings: Optional[List[str]] = None,
    class_names: Sequence[str] = CLASS_NAMES,
) -> Dict[str, str]:
    """Write ``metrics.json`` and ``evaluation_summary.md`` into ``out_dir``."""
    destination = Path(out_dir)
    destination.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": dict(meta or {}),
        "metrics": metrics,
        "confidence_intervals": confidence_intervals,
        "calibration": calibration,
        "failure_cases": failure_cases or [],
        "warnings": warnings or [],
    }
    metrics_path = destination / "metrics.json"
    metrics_path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")

    report_text = render_markdown_report(
        meta=meta,
        metrics=metrics,
        confidence_intervals=confidence_intervals,
        calibration=calibration,
        failure_cases=failure_cases,
        warnings=warnings,
        class_names=class_names,
    )
    report_path = destination / "evaluation_summary.md"
    report_path.write_text(report_text, encoding="utf-8")
    return {"metrics_json": str(metrics_path), "report_markdown": str(report_path)}
