#!/usr/bin/env python3
"""Print a summary of the EyeScan dataset manifest (counts by dataset, partition, label)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.eyescan.training.splits import read_manifest_rows  # noqa: E402


def summarize(manifest_path: str | Path, dataset: Optional[str] = None) -> Dict[str, object]:
    rows = read_manifest_rows(manifest_path)
    if dataset:
        rows = [r for r in rows if (r.get("dataset") or "").strip().lower() == dataset.strip().lower()]
    datasets: Dict[str, Dict[str, object]] = {}
    for row in rows:
        key = (row.get("dataset") or "").strip() or "UNKNOWN"
        partition = (row.get("partition") or "").strip() or "unspecified"
        entry = datasets.setdefault(key, {"total": 0, "partitions": {}, "labels": {}})
        entry["total"] += 1
        entry["partitions"][partition] = entry["partitions"].get(partition, 0) + 1
        label = str(row.get("label", "")).strip() or "?"
        entry["labels"][label] = entry["labels"].get(label, 0) + 1
        patients = entry.setdefault("_patients", set())
        pid = (row.get("patient_id") or "").strip()
        if pid:
            patients.add(pid)
    for entry in datasets.values():
        entry["patients"] = len(entry.pop("_patients"))
    return {"manifest": str(manifest_path), "rows": len(rows), "datasets": datasets}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect an EyeScan dataset manifest.")
    parser.add_argument("--manifest", default=str(_REPO_ROOT / "ml" / "eyescan" / "datasets" / "dataset_manifest.csv"))
    parser.add_argument("--dataset", default=None, help="Limit to one dataset key")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of a table")
    args = parser.parse_args(argv)

    summary = summarize(args.manifest, args.dataset)
    if args.json:
        print(json.dumps(summary, indent=2, sort_keys=True, default=str))
        return 0

    print(f"Manifest: {summary['manifest']}  ({summary['rows']} rows)")
    if not summary["datasets"]:
        print("No rows found (has any dataset been downloaded and built yet?)")
        return 0
    for name, entry in sorted(summary["datasets"].items()):
        print(f"\n[{name}] total={entry['total']} patients={entry['patients']}")
        print("  partitions:", dict(sorted(entry["partitions"].items())))
        print("  labels:    ", dict(sorted(entry["labels"].items(), key=lambda kv: kv[0])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
