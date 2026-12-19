#!/usr/bin/env python3
"""Precompute the EyeScan preprocessing output for a dataset into a cache directory.

The Milestone 2 preprocessing pipeline runs quality assessment and retinal
region detection on the full-resolution image (~1 s per image on CPU). Training
and evaluation read the same deterministic output every epoch, so it can be
computed once and cached as small ``.npz`` files (one per image, uint8 RGB
already cropped/resized and with any chosen enhancement applied).

The cache is keyed by image id and image size inside ``<cache-dir>/<dataset>/``
and is only a speed-up: ``ManifestRetinalDataset(cache_dir=...)`` falls back to
the normal pipeline for any missing or invalid entry, and the dataset/CLI
accepts ``--cache-dir``. Cached files stay in the git-ignored datasets area.

Example (APTOS 2019, 224 px baseline):
    python ml/eyescan/training/build_cache.py \
        --manifest ml/eyescan/datasets/dataset_manifest.csv \
        --dataset APTOS2019 \
        --out ml/eyescan/datasets/processed/APTOS2019_224 \
        --image-size 224 --workers 4
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path
from typing import List, Optional

_REPO_ROOT = Path(__file__).resolve().parents[3]
for _p in (str(_REPO_ROOT), str(_REPO_ROOT / "backend")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from ml.eyescan.training.dataset import ManifestRetinalDataset  # noqa: E402
from ml.eyescan.training.splits import read_manifest_rows  # noqa: E402

DEFAULT_MANIFEST = _REPO_ROOT / "ml" / "eyescan" / "datasets" / "dataset_manifest.csv"

_STATE: dict = {}


def _init_worker(rows, image_size, cache_dir, preset) -> None:
    import cv2

    cv2.setNumThreads(1)
    from app.services.eyescan.preprocessing import PreprocessingConfig

    if preset == "enhanced":
        cfg = PreprocessingConfig(output_size=int(image_size), apply_clahe=True, apply_illumination_norm=True)
    else:
        cfg = PreprocessingConfig(output_size=int(image_size))
    _STATE["dataset"] = ManifestRetinalDataset(
        rows, image_size=int(image_size), augment=False, preprocessing_config=cfg, cache_dir=cache_dir
    )


def _process(index: int) -> int:
    _STATE["dataset"][index]
    return index


def build_cache(
    manifest: str | Path,
    dataset: str,
    out_dir: str | Path,
    image_size: int = 224,
    workers: int = 1,
    preset: str = "default",
    dataset_filter: Optional[str] = None,
) -> dict:
    rows = [
        r for r in read_manifest_rows(manifest)
        if (r.get("dataset") or "").strip().lower() == dataset.strip().lower()
    ]
    if dataset_filter:
        rows = [r for r in rows if (r.get("dataset") or "").strip() == dataset_filter]
    if not rows:
        raise ValueError(f"No manifest rows found for dataset '{dataset}'")
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    started = time.time()
    done = 0
    total = len(rows)
    if workers <= 1:
        _init_worker(rows, image_size, str(out_path), preset)
        for index in range(total):
            _process(index)
            done += 1
            if done % 200 == 0:
                print(f"{done}/{total} cached ({time.time() - started:.0f}s)", flush=True)
    else:
        ctx = mp.get_context("spawn")
        with ctx.Pool(processes=int(workers), initializer=_init_worker, initargs=(rows, image_size, str(out_path), preset)) as pool:
            for _ in pool.imap_unordered(_process, list(range(total)), chunksize=8):
                done += 1
                if done % 200 == 0:
                    print(f"{done}/{total} cached ({time.time() - started:.0f}s)", flush=True)

    files = list((out_path / dataset).glob(f"*_{int(image_size)}.npz")) if (out_path / dataset).exists() else []
    summary = {
        "dataset": dataset,
        "rows": total,
        "cached_files": len(files),
        "image_size": int(image_size),
        "preset": preset,
        "cache_dir": str(out_path),
        "seconds": round(time.time() - started, 1),
    }
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Precompute cached preprocessed images for an EyeScan dataset.")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--out", required=True, help="Cache directory (e.g. ml/eyescan/datasets/processed/APTOS2019_224)")
    parser.add_argument("--image-size", type=int, default=224)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    parser.add_argument("--preprocess-preset", default="default", choices=["default", "enhanced"])
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        summary = build_cache(
            args.manifest, args.dataset, args.out,
            image_size=args.image_size, workers=args.workers, preset=args.preprocess_preset,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
