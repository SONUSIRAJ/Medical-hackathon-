#!/usr/bin/env python3
"""Evaluate a trained EyeScan checkpoint on a manifest split and write honest reports.

Outputs in ``--output-dir``:
    metrics.json           full payload (meta, metrics, bootstrap CIs, calibration, failure cases, warnings)
    evaluation_summary.md  Markdown report
    confusion_matrix.png   confusion-matrix figure (counts)

No threshold tuning happens here: the reported metrics describe the checkpoint
as trained, on the split named. Do not tune on a split and then call it an
untouched test set.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import numpy as np  # noqa: E402

from ml.eyescan.evaluation.calibration import calibration_summary  # noqa: E402
from ml.eyescan.evaluation.confusion_matrix import save_confusion_matrix_figure  # noqa: E402
from ml.eyescan.evaluation.evaluation_report import write_evaluation_outputs  # noqa: E402
from ml.eyescan.evaluation.metrics import (  # noqa: E402
    CLASS_NAMES,
    bootstrap_confidence_intervals,
    compute_classification_metrics,
)
from ml.eyescan.training.dataset import ManifestRetinalDataset, rows_for_split  # noqa: E402
from ml.eyescan.training.models import build_model, load_checkpoint, select_device  # noqa: E402

DEFAULT_MANIFEST = _REPO_ROOT / "ml" / "eyescan" / "datasets" / "dataset_manifest.csv"


def _config_from_meta(meta: Dict[str, object], image_size: int):
    from app.services.eyescan.preprocessing import PreprocessingConfig

    raw = meta.get("preprocessing") or {}
    valid = {f for f in PreprocessingConfig.__dataclass_fields__.keys()}
    kwargs = {k: v for k, v in raw.items() if k in valid}
    kwargs["output_size"] = int(image_size)
    return PreprocessingConfig(**kwargs)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Evaluate an EyeScan checkpoint on a manifest split.")
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--split", default="test", help="train | val | test")
    parser.add_argument("--split-csv", default=None)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--seed", type=int, default=42, help="Bootstrap RNG seed")
    parser.add_argument("--bootstrap-samples", type=int, default=1000)
    parser.add_argument("--max-samples", type=int, default=None)
    parser.add_argument("--failure-cases", type=int, default=20)
    parser.add_argument("--cache-dir", default=None)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    import torch

    payload = load_checkpoint(args.checkpoint)
    meta = payload["meta"]
    arch = str(meta.get("arch", "efficientnet_b0"))
    image_size = int(meta.get("image_size", 384))
    num_classes = int(meta.get("num_classes", 5))
    device = select_device(args.device)

    rows = rows_for_split(args.manifest, args.dataset, args.split, args.split_csv)
    if not rows:
        print(f"ERROR: no rows for dataset={args.dataset} split={args.split}", file=sys.stderr)
        return 2

    cfg = _config_from_meta(meta, image_size)
    dataset = ManifestRetinalDataset(
        rows, image_size=image_size, augment=False, seed=args.seed,
        preprocessing_config=cfg, max_samples=args.max_samples, cache_dir=args.cache_dir,
    )
    loader = torch.utils.data.DataLoader(dataset, batch_size=max(1, args.batch_size), shuffle=False, num_workers=0)

    model = build_model(arch, num_classes=num_classes, pretrained=False)
    model.load_state_dict(payload["model_state"])
    model.to(device)
    model.eval()

    y_true: List[int] = []
    y_pred: List[int] = []
    y_prob: List[List[float]] = []
    image_ids: List[str] = []
    with torch.no_grad():
        for batch in loader:
            logits = model(batch["image"].to(device))
            probs = torch.softmax(logits, dim=-1).cpu().numpy()
            y_true.extend(int(v) for v in batch["label"].numpy().tolist())
            y_pred.extend(int(v) for v in probs.argmax(axis=1).tolist())
            y_prob.extend(probs.tolist())
            image_ids.extend(list(batch["image_id"]))

    metrics = compute_classification_metrics(y_true, y_pred, y_prob, class_names=CLASS_NAMES)
    warnings: List[str] = []
    if len(y_true) < 50:
        warnings.append(f"Evaluation set has only {len(y_true)} images; confidence intervals are wide and unstable.")
    present = sorted(set(y_true))
    missing_classes = [CLASS_NAMES[c] for c in range(num_classes) if c not in present]
    if missing_classes:
        warnings.append("Classes absent from this evaluation split: " + ", ".join(missing_classes) + ".")
    if metrics.get("macro_auroc_ovr") is None:
        warnings.append("Macro AUROC was not computed (it requires all classes to be present in the split).")

    ci = None
    if len(y_true) >= 2:
        ci = bootstrap_confidence_intervals(y_true, y_pred, num_samples=args.bootstrap_samples, seed=args.seed)
    else:
        warnings.append("Bootstrap confidence intervals skipped (fewer than 2 images).")
    calibration = calibration_summary(y_true, y_prob)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cm_path = save_confusion_matrix_figure(
        metrics["confusion_matrix"], out_dir / "confusion_matrix.png",
        title=f"EyeScan {args.dataset} / {args.split} — {arch}",
    )

    # Failure cases: misclassified images, highest confidence first.
    row_by_id = {r["image_id"]: r for r in dataset.rows}
    failures = []
    for image_id, t, p, probs in zip(image_ids, y_true, y_pred, y_prob):
        if t != p:
            failures.append(
                {
                    "image_id": image_id,
                    "true_label": t,
                    "true_name": CLASS_NAMES[t] if 0 <= t < len(CLASS_NAMES) else str(t),
                    "pred_label": p,
                    "pred_name": CLASS_NAMES[p] if 0 <= p < len(CLASS_NAMES) else str(p),
                    "confidence": float(max(probs)),
                    "relative_path": (row_by_id.get(image_id) or {}).get("relative_path", ""),
                }
            )
    failures.sort(key=lambda item: -item["confidence"])
    failure_cases = failures[: max(0, args.failure_cases)]

    report_meta = {
        "checkpoint": str(args.checkpoint),
        "dataset": args.dataset,
        "split": args.split,
        "n_images": len(y_true),
        "architecture": arch,
        "image_size": image_size,
        "device": str(device),
        "seed": args.seed,
        "bootstrap_samples": args.bootstrap_samples,
        "source_manifest": str(args.manifest),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "notes": "Research prototype evaluation; no clinical validation. Metrics are reported for this split only.",
    }
    outputs = write_evaluation_outputs(
        out_dir,
        meta=report_meta,
        metrics=metrics,
        confidence_intervals=ci,
        calibration=calibration,
        failure_cases=failure_cases,
        warnings=warnings,
        class_names=CLASS_NAMES,
    )
    print(
        f"Evaluated {len(y_true)} images from {args.dataset}/{args.split}: "
        f"accuracy={metrics['accuracy']:.4f} macro_f1={metrics['macro_f1']:.4f} qwk={metrics['quadratic_weighted_kappa']:.4f}"
    )
    print(f"Outputs: {outputs['metrics_json']}, {outputs['report_markdown']}, {cm_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
