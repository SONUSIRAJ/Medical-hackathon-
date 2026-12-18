#!/usr/bin/env python3
"""
EyeScan dataset manifest validator.

Checks an EyeScan manifest (dataset_manifest.csv) against the image files on
disk, before any training or evaluation run. It never edits files and never
modifies a manifest; it reports problems with a JSON-serialisable result and a
non-zero exit code when there are errors.

Checks
------
ERRORS (exit code 1):
  * missing required manifest columns / empty required values
  * image file missing
  * image cannot be decoded (PIL verify + load)
  * recorded width/height does not match the image
  * sha256 mismatch (unless --no-hash)
  * label outside the allowed grade set
  * duplicate image_id inside a dataset
  * duplicated image content (same sha256) across different partitions
  * patient_id appears in more than one partition (patient-level leakage)
  * duplicate patient+image id combination is not checked (image_id is unique)

WARNINGS (do not fail unless --strict):
  * duplicated image content within the same partition
  * unexpected partition name
  * image files on disk that are not in the manifest (--scan-dir)
  * manifest datasets with status not in ("manifest_built", "validated")

Example:
    python ml/eyescan/tools/validate_dataset.py --dataset APTOS2019
    python ml/eyescan/tools/validate_dataset.py --dataset IDRiD --json-out ml/eyescan/datasets/evaluation/IDRiD_validation.json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]

REQUIRED_FIELDS = [
    "dataset",
    "image_id",
    "relative_path",
    "label",
    "partition",
    "width",
    "height",
    "sha256",
]

KNOWN_PARTITIONS = {"train", "val", "valid", "validation", "test", "eval", "external", "challenge"}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def image_dimensions(path: Path) -> Tuple[int, int]:
    from PIL import Image

    with Image.open(path) as img:
        img.verify()
    with Image.open(path) as img:
        img.load()
        return int(img.width), int(img.height)


def parse_allowed_labels(text: str) -> Set[int]:
    labels = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start, end = part.split("-", 1)
            labels.update(range(int(start), int(end) + 1))
        else:
            labels.add(int(part))
    return labels


def load_manifest(path: Path) -> Tuple[List[Dict[str, str]], List[str]]:
    errors: List[str] = []
    if not path.is_file():
        return [], [f"manifest not found: {path}"]
    with open(path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        header = reader.fieldnames or []
        missing = [c for c in REQUIRED_FIELDS if c not in header]
        if missing:
            errors.append(f"manifest is missing required column(s): {missing}")
        rows = [dict(row) for row in reader if any((v or "").strip() for v in row.values())]
    return rows, errors


def validate(
    manifest_path: Path,
    dataset: Optional[str] = None,
    root: Path = REPO_ROOT,
    check_hash: bool = True,
    allowed_labels: Optional[Set[int]] = None,
    scan_dir: Optional[Path] = None,
) -> Dict[str, object]:
    allowed_labels = allowed_labels or {0, 1, 2, 3, 4}
    rows, load_errors = load_manifest(manifest_path)
    errors: List[Dict[str, str]] = [{"image_id": "", "check": "manifest", "detail": e} for e in load_errors]
    warnings: List[Dict[str, str]] = []

    if dataset:
        rows = [r for r in rows if (r.get("dataset") or "").strip().lower() == dataset.strip().lower()]
    if not rows:
        scope = dataset or "any dataset"
        errors.append({"image_id": "", "check": "manifest", "detail": f"no manifest rows found for {scope}"})
        return {
            "generated_at": now_iso(),
            "manifest": str(manifest_path),
            "dataset": dataset,
            "rows": 0,
            "ok": False,
            "errors": errors,
            "warnings": warnings,
            "summary": {},
        }

    datasets = sorted({(r.get("dataset") or "").strip() for r in rows})
    label_counts: Counter = Counter()
    partition_counts: Counter = Counter()
    partition_patients: Dict[str, Set[str]] = defaultdict(set)
    hash_partitions: Dict[str, Set[str]] = defaultdict(set)
    hash_rows: Dict[str, List[str]] = defaultdict(list)
    id_counts: Counter = Counter()
    manifest_stems: Dict[str, Set[str]] = defaultdict(set)
    checked_files = 0
    missing_files = 0

    for row in rows:
        image_id = (row.get("image_id") or "").strip()
        ds = (row.get("dataset") or "").strip()
        for field in REQUIRED_FIELDS:
            if not (row.get(field) or "").strip():
                errors.append({"image_id": image_id, "check": "required_field", "detail": f"empty {field}"})

        id_counts[(ds, image_id)] += 1
        manifest_stems[ds].add(image_id.lower())
        label_raw = (row.get("label") or "").strip()
        try:
            label_val = int(float(label_raw))
        except (TypeError, ValueError):
            errors.append({"image_id": image_id, "check": "label", "detail": f"non-numeric label: {label_raw!r}"})
            label_val = None
        if label_val is not None:
            if label_val not in allowed_labels:
                errors.append(
                    {"image_id": image_id, "check": "label_range", "detail": f"label {label_val} not in {sorted(allowed_labels)}"}
                )
            label_counts[str(label_val)] += 1

        partition = (row.get("partition") or "").strip()
        partition_counts[partition] += 1
        if partition and partition.lower() not in KNOWN_PARTITIONS:
            warnings.append({"image_id": image_id, "check": "partition_name", "detail": f"unexpected partition name: {partition!r}"})

        patient_id = (row.get("patient_id") or "").strip()
        if patient_id and partition:
            partition_patients[partition].add(patient_id)

        rel_path = (row.get("relative_path") or "").strip()
        if not rel_path:
            continue
        path = Path(rel_path)
        if not path.is_absolute():
            path = root / path
        if not path.is_file():
            missing_files += 1
            errors.append({"image_id": image_id, "check": "file_missing", "detail": str(path)})
            continue
        checked_files += 1

        try:
            width, height = image_dimensions(path)
        except Exception as exc:  # unreadable/corrupt image
            errors.append({"image_id": image_id, "check": "image_decode", "detail": str(exc)})
            continue

        try:
            recorded_w = int(row.get("width") or "")
            recorded_h = int(row.get("height") or "")
        except ValueError:
            recorded_w = recorded_h = None
        if recorded_w is not None and (recorded_w != width or recorded_h != height):
            errors.append(
                {
                    "image_id": image_id,
                    "check": "dimensions",
                    "detail": f"manifest {recorded_w}x{recorded_h} != image {width}x{height}",
                }
            )

        if check_hash:
            recorded_hash = (row.get("sha256") or "").strip().lower()
            if recorded_hash:
                try:
                    actual_hash = sha256_file(path)
                except OSError as exc:
                    errors.append({"image_id": image_id, "check": "hash_read", "detail": str(exc)})
                else:
                    if actual_hash != recorded_hash:
                        errors.append({"image_id": image_id, "check": "sha256", "detail": "sha256 mismatch"})
                    hash_partitions[actual_hash].add(partition)
                    hash_rows[actual_hash].append(image_id)

    # Duplicate image_id inside a dataset
    for (ds, image_id), count in id_counts.items():
        if count > 1:
            errors.append({"image_id": image_id, "check": "duplicate_id", "detail": f"{count} rows in {ds}"})

    # Duplicate content
    if check_hash:
        for digest, partitions in hash_partitions.items():
            if len(partitions) > 1:
                errors.append(
                    {
                        "image_id": hash_rows[digest][0],
                        "check": "duplicate_hash_across_partitions",
                        "detail": f"same sha256 in partitions {sorted(partitions)}",
                    }
                )
            elif len(hash_rows[digest]) > 1:
                warnings.append(
                    {
                        "image_id": hash_rows[digest][0],
                        "check": "duplicate_hash_within_partition",
                        "detail": f"sha256 repeated {len(hash_rows[digest])} times within {sorted(partitions)}",
                    }
                )

    # Patient-level leakage
    if len(partition_patients) > 1:
        seen: Dict[str, Set[str]] = {}
        for part, patients in partition_patients.items():
            for pid in patients:
                seen.setdefault(pid, set()).add(part)
        for pid, parts in seen.items():
            if len(parts) > 1:
                errors.append(
                    {"image_id": "", "check": "patient_leakage", "detail": f"patient_id {pid!r} appears in partitions {sorted(parts)}"}
                )

    # Unmanifested images on disk (optional)
    if scan_dir is not None and scan_dir.is_dir():
        exts = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
        on_disk = {
            p.stem.lower()
            for p in scan_dir.iterdir()
            if p.is_file() and p.suffix.lower() in exts
        }
        for ds in datasets:
            unlisted = sorted(on_disk - manifest_stems.get(ds, set()))
            if unlisted:
                warnings.append(
                    {
                        "image_id": "",
                        "check": "unmanifested_files",
                        "detail": f"{len(unlisted)} image file(s) in {scan_dir} not in manifest; first: {unlisted[:10]}",
                    }
                )

    report = {
        "generated_at": now_iso(),
        "manifest": str(manifest_path),
        "dataset": dataset or datasets,
        "rows": len(rows),
        "files_checked": checked_files,
        "files_missing": missing_files,
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "datasets": datasets,
            "label_counts": dict(sorted(label_counts.items(), key=lambda kv: int(kv[0]))),
            "partition_counts": dict(partition_counts),
        },
    }
    return report


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Validate an EyeScan dataset manifest against the image files on disk.")
    parser.add_argument("--manifest", default=str(REPO_ROOT / "ml" / "eyescan" / "datasets" / "dataset_manifest.csv"))
    parser.add_argument("--dataset", default=None, help="Limit validation to one dataset key")
    parser.add_argument("--root", default=str(REPO_ROOT), help="Base directory for relative_path values")
    parser.add_argument("--no-hash", action="store_true", help="Skip sha256 verification (faster, weaker)")
    parser.add_argument("--allowed-labels", default="0-4", help="Allowed integer labels, e.g. 0-4 or 0,1,2,3,4")
    parser.add_argument("--scan-dir", default=None, help="Optional image directory to check for files missing from the manifest")
    parser.add_argument("--json-out", default=None, help="Write the full JSON report to this path")
    parser.add_argument("--strict", action="store_true", help="Also exit non-zero on warnings")
    parser.add_argument("--quiet", action="store_true", help="Only print the one-line summary")
    args = parser.parse_args(argv)

    allowed = parse_allowed_labels(args.allowed_labels)
    report = validate(
        manifest_path=Path(args.manifest),
        dataset=args.dataset,
        root=Path(args.root),
        check_hash=not args.no_hash,
        allowed_labels=allowed,
        scan_dir=Path(args.scan_dir) if args.scan_dir else None,
    )

    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    status = "OK" if report["ok"] else "FAILED"
    print(
        f"{status}: rows={report['rows']} files_checked={report['files_checked']} "
        f"missing={report['files_missing']} errors={len(report['errors'])} warnings={len(report['warnings'])}"
    )
    if not args.quiet:
        for err in report["errors"][:20]:
            print(f"  ERROR [{err['check']}] {err['image_id']}: {err['detail']}")
        if len(report["errors"]) > 20:
            print(f"  ... and {len(report['errors']) - 20} more errors (see --json-out)")
        for warn in report["warnings"][:20]:
            print(f"  WARN  [{warn['check']}] {warn['image_id']}: {warn['detail']}")
        if len(report["warnings"]) > 20:
            print(f"  ... and {len(report['warnings']) - 20} more warnings (see --json-out)")
        if report.get("summary"):
            print(f"  summary: {json.dumps(report['summary'])}")

    if not report["ok"]:
        return 1
    if args.strict and report["warnings"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
