#!/usr/bin/env python3
"""Copy a trained EyeScan checkpoint + model card into the (git-ignored) models directory.

The exported bundle is what a later inference service (Milestone 5/6) will load:
    ml/eyescan/models/diabetic_retinopathy/<version>/dr_<arch>.pt
    ml/eyescan/models/diabetic_retinopathy/<version>/model_card.json
Weights are git-ignored and must never be committed.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.eyescan.training.models import load_checkpoint  # noqa: E402

DEFAULT_MODELS_DIR = _REPO_ROOT / "ml" / "eyescan" / "models" / "diabetic_retinopathy"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export an EyeScan checkpoint into the models directory with a model card.")
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--output-dir", default=str(DEFAULT_MODELS_DIR))
    parser.add_argument("--version", default="v1")
    parser.add_argument("--notes", default="")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    source = Path(args.checkpoint)
    payload = load_checkpoint(source)
    meta = payload.get("meta") or {}
    arch = str(meta.get("arch", "efficientnet_b0"))

    destination_dir = Path(args.output_dir) / args.version
    destination_dir.mkdir(parents=True, exist_ok=True)
    weight_path = destination_dir / f"dr_{arch}.pt"
    shutil.copy2(source, weight_path)

    model_card = {
        "name": "eyescan_dr",
        "version": args.version,
        "architecture": arch,
        "num_classes": int(meta.get("num_classes", 5)),
        "image_size": meta.get("image_size"),
        "class_names": ["No DR", "Mild NPDR", "Moderate NPDR", "Severe NPDR", "PDR"],
        "preprocessing": meta.get("preprocessing"),
        "preprocessing_hash": meta.get("preprocessing_hash"),
        "training_config": meta.get("config"),
        "training_datasets": meta.get("datasets"),
        "best_epoch": meta.get("epoch"),
        "validation_metrics": meta.get("val_metrics"),
        "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_checkpoint": str(source),
        "notes": args.notes,
        "status": "research prototype — not clinically validated, not a medical device",
    }
    card_path = destination_dir / "model_card.json"
    card_path.write_text(json.dumps(model_card, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    print(f"Exported {weight_path} and {card_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
