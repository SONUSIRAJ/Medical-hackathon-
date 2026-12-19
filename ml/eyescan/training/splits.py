"""Deterministic, patient-grouped, label-stratified train/val splits for EyeScan.

Reads the dataset manifest (one row per image), keeps official test/validation
partitions untouched, and splits the remaining rows into train and val:

- if any row carries a ``patient_id``, all images of a patient stay in one split;
- otherwise each image is its own group (no patient ids in APTOS/EyePACS/IDRiD);
- groups sharing an identical image sha256 are merged, so exact duplicates stay
  in one split and validation images are never leaked from training;
- the split is stratified by the label of each group and seeded for reproducibility.

The output CSV is the single record of the split; evaluate/train scripts read it
through ``load_split_map``. Official test data is never used for training.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

SPLIT_COLUMNS = ["dataset", "image_id", "split", "label", "patient_id", "relative_path"]

TEST_PARTITION_NAMES = {"test", "eval", "external", "challenge"}
VAL_PARTITION_NAMES = {"val", "valid", "validation"}


def read_manifest_rows(manifest_path: str | Path) -> List[Dict[str, str]]:
    with open(manifest_path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        return [dict(row) for row in reader if any((v or "").strip() for v in row.values())]


def load_split_map(split_csv: str | Path) -> Dict[Tuple[str, str], str]:
    mapping: Dict[Tuple[str, str], str] = {}
    with open(split_csv, "r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            dataset = (row.get("dataset") or "").strip()
            image_id = (row.get("image_id") or "").strip()
            split = (row.get("split") or "").strip().lower()
            if dataset and image_id and split:
                mapping[(dataset, image_id)] = split
    return mapping


def build_splits(
    manifest_path: str | Path,
    dataset: str,
    out_csv: str | Path,
    *,
    seed: int = 42,
    val_fraction: float = 0.15,
    test_fraction: float = 0.0,
) -> Dict[str, object]:
    """Create ``out_csv`` with a deterministic train/val/test split; return a summary.

    ``test_fraction`` carves an additional held-out test split from the pool
    (raw training partition); ``0`` keeps the previous behaviour (only val).
    """
    if not (0.0 <= val_fraction < 1.0):
        raise ValueError("val_fraction must be in [0, 1)")
    if not (0.0 <= test_fraction < 1.0):
        raise ValueError("test_fraction must be in [0, 1)")
    if val_fraction + test_fraction >= 1.0:
        raise ValueError("val_fraction + test_fraction must be < 1")
    rows = [r for r in read_manifest_rows(manifest_path) if (r.get("dataset") or "").strip().lower() == dataset.strip().lower()]
    if not rows:
        raise ValueError(f"No manifest rows found for dataset '{dataset}'")

    split_for: Dict[str, str] = {}
    pool: List[Dict[str, str]] = []
    for row in rows:
        image_id = row["image_id"]
        partition = (row.get("partition") or "").strip().lower()
        if partition in TEST_PARTITION_NAMES:
            split_for[image_id] = "test"
        elif partition in VAL_PARTITION_NAMES:
            split_for[image_id] = "val"
        else:
            pool.append(row)

    # Group pool rows (patient-level when patient ids exist, otherwise image-level).
    has_patient_ids = any((r.get("patient_id") or "").strip() for r in pool)
    groups: Dict[str, List[Dict[str, str]]] = {}
    for row in pool:
        patient_id = (row.get("patient_id") or "").strip()
        if has_patient_ids and patient_id:
            key = f"patient:{patient_id}"
        else:
            key = f"image:{row['image_id']}"
        groups.setdefault(key, []).append(row)

    # Merge groups that share identical image content (sha256): exact duplicates
    # must stay in the same split so validation images are never seen in training.
    parent = {key: key for key in groups}

    def _find(key: str) -> str:
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    hash_owner: Dict[str, str] = {}
    duplicate_merges = 0
    for key, group_rows in groups.items():
        for row in group_rows:
            digest = (row.get("sha256") or "").strip().lower()
            if not digest:
                continue
            owner = hash_owner.get(digest)
            if owner is None:
                hash_owner[digest] = key
                continue
            root_a, root_b = _find(owner), _find(key)
            if root_a != root_b:
                parent[root_b] = root_a
                duplicate_merges += 1
    if duplicate_merges:
        merged: Dict[str, List[Dict[str, str]]] = {}
        for key, group_rows in groups.items():
            merged.setdefault(_find(key), []).extend(group_rows)
        groups = merged

    rng = np.random.default_rng(int(seed))
    by_class: Dict[int, List[str]] = {}
    group_label: Dict[str, int] = {}
    for key, group_rows in groups.items():
        parsed = []
        for row in group_rows:
            try:
                parsed.append(int(float(row["label"])))
            except (TypeError, ValueError):
                continue
        if parsed:
            # majority label of the group (ties resolved to the lower grade)
            counts = {lbl: parsed.count(lbl) for lbl in set(parsed)}
            label = sorted(counts, key=lambda lbl: (-counts[lbl], lbl))[0]
        else:
            label = -1
        group_label[key] = label
        by_class.setdefault(label, []).append(key)

    test_keys = set()
    val_keys = set()
    for label in sorted(by_class):
        keys = sorted(by_class[label])
        rng.shuffle(keys)
        remaining = keys
        if test_fraction > 0 and len(keys) >= 3:
            n_test = int(round(len(keys) * float(test_fraction)))
            n_test = min(n_test, len(keys) - 2)  # keep at least one train and one val group
            if n_test > 0:
                test_keys.update(keys[:n_test])
                remaining = keys[n_test:]
        if len(remaining) < 2:
            continue  # keep a single group in train so nothing is lost
        n_val = max(1, int(round(len(remaining) * float(val_fraction))))
        n_val = min(n_val, len(remaining) - 1)
        val_keys.update(remaining[:n_val])

    if not val_keys and len(groups) >= 2:
        # Ensure a non-empty validation split on tiny datasets.
        all_keys = [k for k in sorted(groups) if k not in test_keys]
        if len(all_keys) >= 2:
            pick = all_keys[int(rng.integers(0, len(all_keys)))]
            val_keys.add(pick)

    for key, group_rows in groups.items():
        if key in test_keys:
            destination = "test"
        elif key in val_keys:
            destination = "val"
        else:
            destination = "train"
        for row in group_rows:
            split_for[row["image_id"]] = destination

    out_rows = []
    for row in rows:
        out_rows.append(
            {
                "dataset": row.get("dataset", ""),
                "image_id": row["image_id"],
                "split": split_for[row["image_id"]],
                "label": row.get("label", ""),
                "patient_id": row.get("patient_id", ""),
                "relative_path": row.get("relative_path", ""),
            }
        )
    order = {"train": 0, "val": 1, "test": 2}
    out_rows.sort(key=lambda r: (order.get(r["split"], 9), r["image_id"].lower()))

    destination_path = Path(out_csv)
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    with open(destination_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SPLIT_COLUMNS)
        writer.writeheader()
        for row in out_rows:
            writer.writerow(row)

    split_counts: Dict[str, int] = {"train": 0, "val": 0, "test": 0}
    class_counts: Dict[str, Dict[str, int]] = {"train": {}, "val": {}, "test": {}}
    patients: Dict[str, set] = {"train": set(), "val": set(), "test": set()}
    for row in out_rows:
        split = row["split"]
        split_counts[split] = split_counts.get(split, 0) + 1
        label = str(row["label"])
        class_counts.setdefault(split, {})[label] = class_counts.setdefault(split, {}).get(label, 0) + 1
        if row.get("patient_id"):
            patients.setdefault(split, set()).add(row["patient_id"])

    n_train_val = split_counts["train"] + split_counts["val"]
    return {
        "dataset": dataset,
        "total_rows": len(out_rows),
        "split_counts": split_counts,
        "class_counts": class_counts,
        "grouped_by_patient": bool(has_patient_ids),
        "duplicate_hash_groups_merged": int(duplicate_merges),
        "patients_per_split": {k: len(v) for k, v in patients.items()},
        "seed": int(seed),
        "val_fraction_requested": float(val_fraction),
        "val_fraction_achieved": (split_counts["val"] / n_train_val) if n_train_val else 0.0,
        "test_fraction_requested": float(test_fraction),
        "test_fraction_achieved": (split_counts["test"] / (n_train_val + split_counts["test"])) if (n_train_val + split_counts["test"]) else 0.0,
        "split_csv": str(destination_path),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Build a deterministic train/val/test split CSV from the EyeScan manifest.")
    parser.add_argument("--manifest", default=str(_REPO_ROOT / "ml" / "eyescan" / "datasets" / "dataset_manifest.csv"))
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--out", required=True, help="Output split CSV path")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--val-fraction", type=float, default=0.15)
    parser.add_argument("--test-fraction", type=float, default=0.0, help="Optional held-out test split fraction from the train pool (default 0: none)")
    args = parser.parse_args(argv)
    try:
        summary = build_splits(
            args.manifest, args.dataset, args.out,
            seed=args.seed, val_fraction=args.val_fraction, test_fraction=args.test_fraction,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
