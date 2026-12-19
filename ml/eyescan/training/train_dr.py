#!/usr/bin/env python3
"""EyeScan five-class DR baseline training CLI.

Reproducible single-model trainer:
- reads processed data from the manifest (never mutates or downloads datasets);
- uses the Milestone 2 preprocessing pipeline (config recorded in the checkpoint);
- seeds random/numpy/torch, logs per-epoch metrics, saves config + history;
- early-stopping and best checkpoint selection on validation macro-F1;
- saves checkpoints/metrics under ``--output-dir`` (never inside Git-tracked paths).

Real training needs a downloaded, labelled dataset (APTOS 2019 / IDRiD first).
On a CPU-only machine use a tiny ``--max-samples`` smoke run only; full training
is intended for Apple Silicon MPS (small runs) or a cloud GPU.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import numpy as np  # noqa: E402

from ml.eyescan.evaluation.metrics import CLASS_NAMES, compute_classification_metrics  # noqa: E402
from ml.eyescan.training.dataset import ManifestRetinalDataset, rows_for_split  # noqa: E402
from ml.eyescan.training.losses import build_loss, compute_class_weights  # noqa: E402
from ml.eyescan.training.models import build_model, count_parameters, save_checkpoint, select_device  # noqa: E402

DEFAULT_MANIFEST = _REPO_ROOT / "ml" / "eyescan" / "datasets" / "dataset_manifest.csv"
DEFAULT_RUNS_DIR = _REPO_ROOT / "ml" / "eyescan" / "runs"


def _seed_everything(seed: int) -> None:
    import torch

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def _preprocessing_config(image_size: int, preset: str):
    from app.services.eyescan.preprocessing import PreprocessingConfig  # noqa: F401 (path added by dataset import)

    if preset == "enhanced":
        return PreprocessingConfig(
            output_size=int(image_size), apply_clahe=True, apply_illumination_norm=True
        )
    return PreprocessingConfig(output_size=int(image_size))


def _rows_for_datasets(manifest: str, datasets: Sequence[str], split: str, split_csv: Optional[str]):
    rows: List[Dict[str, str]] = []
    for dataset in datasets:
        rows.extend(rows_for_split(manifest, dataset, split, split_csv))
    return rows


def _evaluate(model, loader, criterion, device, torch_mod) -> Dict[str, object]:
    model.eval()
    losses: List[float] = []
    y_true: List[int] = []
    y_pred: List[int] = []
    y_prob: List[List[float]] = []
    with torch_mod.no_grad():
        for batch in loader:
            images = batch["image"].to(device)
            labels = batch["label"].to(device)
            logits = model(images)
            loss = criterion(logits, labels)
            losses.append(float(loss.item()))
            probs = torch_mod.softmax(logits, dim=-1).cpu().numpy()
            preds = probs.argmax(axis=1)
            y_true.extend(int(v) for v in labels.cpu().numpy().tolist())
            y_pred.extend(int(v) for v in preds.tolist())
            y_prob.extend(probs.tolist())
    metrics = compute_classification_metrics(y_true, y_pred, y_prob, class_names=CLASS_NAMES)
    metrics["loss"] = float(np.mean(losses)) if losses else None
    return metrics


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Train an EyeScan five-class DR baseline.")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--dataset", required=True, help="Manifest dataset key, e.g. APTOS2019 (comma-separated allowed)")
    parser.add_argument("--split-csv", default=None, help="Split CSV from ml/eyescan/training/splits.py (optional; else manifest partition is used)")
    parser.add_argument("--arch", default="efficientnet_b0", choices=["efficientnet_b0", "resnet50"])
    parser.add_argument("--no-pretrained", action="store_true", help="Do not download ImageNet weights (offline smoke tests)")
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--image-size", type=int, default=384)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--loss", default="weighted_ce", choices=["ce", "weighted_ce", "focal"])
    parser.add_argument("--focal-gamma", type=float, default=2.0)
    parser.add_argument("--label-smoothing", type=float, default=0.0)
    parser.add_argument("--class-weights", default="auto", choices=["auto", "none"])
    parser.add_argument("--preprocess-preset", default="default", choices=["default", "enhanced"])
    parser.add_argument("--early-stopping-patience", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument("--cache-dir", default=None, help="Optional directory of cached preprocessed images (see build_cache.py)")
    parser.add_argument("--device", default="auto", help="auto | cpu | cuda | mps")
    parser.add_argument("--max-samples", type=int, default=None, help="Debug/smoke subset size (first N rows per split)")
    parser.add_argument("--output-dir", default=None)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    import torch
    import torchvision

    _seed_everything(args.seed)
    device = select_device(args.device)
    datasets = [d.strip() for d in args.dataset.split(",") if d.strip()]
    if not datasets:
        print("ERROR: --dataset is required", file=sys.stderr)
        return 2

    rows_train = _rows_for_datasets(args.manifest, datasets, "train", args.split_csv)
    rows_val = _rows_for_datasets(args.manifest, datasets, "val", args.split_csv)
    if not rows_train:
        print(
            "ERROR: no training rows found. Have the datasets been downloaded and the manifest built? "
            "If the manifest has no 'val' partition, create splits first with ml/eyescan/training/splits.py.",
            file=sys.stderr,
        )
        return 2
    if not rows_val:
        print(
            "ERROR: no validation rows found. Build a split CSV with ml/eyescan/training/splits.py and pass --split-csv.",
            file=sys.stderr,
        )
        return 2

    cfg = _preprocessing_config(args.image_size, args.preprocess_preset)
    train_ds = ManifestRetinalDataset(
        rows_train, image_size=args.image_size, augment=True, seed=args.seed,
        preprocessing_config=cfg, max_samples=args.max_samples, cache_dir=args.cache_dir,
    )
    val_ds = ManifestRetinalDataset(
        rows_val, image_size=args.image_size, augment=False, seed=args.seed,
        preprocessing_config=cfg, max_samples=args.max_samples, cache_dir=args.cache_dir,
    )

    train_loader = torch.utils.data.DataLoader(
        train_ds, batch_size=max(1, args.batch_size), shuffle=True, num_workers=max(0, args.num_workers),
        generator=torch.Generator().manual_seed(args.seed),
    )
    val_loader = torch.utils.data.DataLoader(
        val_ds, batch_size=max(1, args.batch_size), shuffle=False, num_workers=max(0, args.num_workers)
    )

    model = build_model(args.arch, num_classes=5, pretrained=not args.no_pretrained).to(device)
    class_weights = compute_class_weights(train_ds.labels, 5) if args.class_weights == "auto" else None
    if class_weights is not None:
        class_weights = class_weights.to(device)
    if args.loss == "focal":
        criterion = build_loss("focal", class_weights, gamma=args.focal_gamma)
    else:
        criterion = build_loss(args.loss, class_weights if args.loss == "weighted_ce" else None, label_smoothing=args.label_smoothing)

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, args.epochs))

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.output_dir) if args.output_dir else (DEFAULT_RUNS_DIR / f"dr_{'_'.join(datasets)}_{args.arch}_{timestamp}")
    out_dir.mkdir(parents=True, exist_ok=True)

    run_config = {
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "args": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()},
        "datasets": datasets,
        "train_rows": len(train_ds),
        "val_rows": len(val_ds),
        "train_label_counts": {str(k): v for k, v in sorted(train_ds.label_counts().items())},
        "val_label_counts": {str(k): v for k, v in sorted(val_ds.label_counts().items())},
        "device": str(device),
        "torch": torch.__version__,
        "torchvision": torchvision.__version__,
        "model_parameters": count_parameters(model),
        "preprocessing": cfg.to_dict(),
        "preprocessing_hash": cfg.config_hash(),
        "loss_name": args.loss,
        "class_weights": class_weights.detach().cpu().tolist() if class_weights is not None else None,
        "seeds": {"python": args.seed, "numpy": args.seed, "torch": args.seed},
    }
    (out_dir / "config.json").write_text(json.dumps(run_config, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")

    history: List[Dict[str, object]] = []
    best_macro_f1 = -1.0
    best_epoch = 0
    best_val_metrics: Dict[str, object] = {}
    epochs_without_improvement = 0

    print(f"Training {args.arch} on {datasets}: {len(train_ds)} train / {len(val_ds)} val rows, device={device}, image_size={args.image_size}")
    for epoch in range(1, max(1, args.epochs) + 1):
        started = time.time()
        train_ds.set_epoch(epoch)
        model.train()
        total_loss = 0.0
        seen = 0
        for batch in train_loader:
            images = batch["image"].to(device)
            labels = batch["label"].to(device)
            optimizer.zero_grad()
            logits = model(images)
            loss = criterion(logits, labels)
            loss.backward()
            optimizer.step()
            batch_size = int(labels.size(0))
            total_loss += float(loss.item()) * batch_size
            seen += batch_size
        scheduler.step()
        train_loss = total_loss / max(1, seen)

        val_metrics = _evaluate(model, val_loader, criterion, device, torch)
        entry = {
            "epoch": epoch,
            "train_loss": train_loss,
            "val_loss": val_metrics.get("loss"),
            "val_accuracy": val_metrics.get("accuracy"),
            "val_macro_f1": val_metrics.get("macro_f1"),
            "val_qwk": val_metrics.get("quadratic_weighted_kappa"),
            "lr": float(optimizer.param_groups[0]["lr"]),
            "seconds": round(time.time() - started, 2),
        }
        history.append(entry)
        print(
            f"epoch {epoch}/{args.epochs} train_loss={train_loss:.4f} val_loss={entry['val_loss']:.4f} "
            f"val_acc={entry['val_accuracy']:.4f} val_macro_f1={entry['val_macro_f1']:.4f} "
            f"val_qwk={entry['val_qwk']:.4f} ({entry['seconds']}s)"
        )

        if float(val_metrics.get("macro_f1", 0.0)) > best_macro_f1 + 1e-9:
            best_macro_f1 = float(val_metrics["macro_f1"])
            best_epoch = epoch
            epochs_without_improvement = 0
            best_val_metrics = {k: v for k, v in val_metrics.items() if k != "per_class"} | {"per_class": val_metrics.get("per_class")}
            checkpoint_meta = {
                "arch": args.arch,
                "num_classes": 5,
                "image_size": int(args.image_size),
                "datasets": datasets,
                "epoch": epoch,
                "val_metrics": {
                    "accuracy": val_metrics.get("accuracy"),
                    "macro_f1": val_metrics.get("macro_f1"),
                    "quadratic_weighted_kappa": val_metrics.get("quadratic_weighted_kappa"),
                    "n": val_metrics.get("n"),
                },
                "preprocessing": cfg.to_dict(),
                "preprocessing_hash": cfg.config_hash(),
                "config": run_config["args"],
                "saved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            save_checkpoint(out_dir / "best.pt", model, checkpoint_meta)
            (out_dir / "best_val_metrics.json").write_text(
                json.dumps(best_val_metrics, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8"
            )
        else:
            epochs_without_improvement += 1
            if epochs_without_improvement >= max(1, args.early_stopping_patience):
                print(f"Early stopping at epoch {epoch} (no improvement for {epochs_without_improvement} epoch(s)).")
                break

    (out_dir / "history.json").write_text(
        json.dumps(
            {"history": history, "best_epoch": best_epoch, "best_val_macro_f1": best_macro_f1, "finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
            indent=2,
            sort_keys=True,
            default=str,
        )
        + "\n",
        encoding="utf-8",
    )
    (out_dir / "best_val_metrics.json").write_text(
        json.dumps(best_val_metrics, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8"
    )
    print(f"Best epoch {best_epoch} val_macro_f1={best_macro_f1:.4f}; outputs in {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
