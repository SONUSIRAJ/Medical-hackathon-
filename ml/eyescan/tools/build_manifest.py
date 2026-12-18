#!/usr/bin/env python3
"""
EyeScan dataset manifest builder.

Scans a dataset directory (raw, untouched images) plus its label CSV and writes
rows into the shared EyeScan manifest CSV and summary statistics JSON.

This tool only *records* what is on disk. It never downloads data, never
modifies images, and never invents labels: an image without a label row, or a
label row without an image, is reported instead of guessed.

Manifest columns (one row per image):
    dataset, image_id, relative_path, label, label_name, partition,
    patient_id, eye, width, height, sha256, source

Example (APTOS 2019 after download, from the repo root):
    python ml/eyescan/tools/build_manifest.py \
        --dataset APTOS2019 \
        --images-dir ml/eyescan/datasets/raw/APTOS2019/train_images \
        --labels-csv ml/eyescan/datasets/raw/APTOS2019/train.csv \
        --id-column id_code --label-column diagnosis \
        --partition train --source "Kaggle aptos2019-blindness-detection"

Example (IDRiD disease grading, labels CSV in the official archive):
    python ml/eyescan/tools/build_manifest.py \
        --dataset IDRiD \
        --images-dir ml/eyescan/datasets/raw/IDRiD/1. Original Images/a. Training Set \
        --labels-csv "<path to IDRiD_Disease Grading_Training Labels.csv>" \
        --id-column "Image name" --label-column "Retinopathy grade" \
        --partition train --source "IDRiD (IEEE DataPort)"
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]

MANIFEST_FIELDS = [
    "dataset",
    "image_id",
    "relative_path",
    "label",
    "label_name",
    "partition",
    "patient_id",
    "eye",
    "width",
    "height",
    "sha256",
    "source",
]

ICDR5_NAMES = {
    0: "No DR",
    1: "Mild NPDR",
    2: "Moderate NPDR",
    3: "Severe NPDR",
    4: "PDR",
}
ICDR5_GRADES = set(ICDR5_NAMES)

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def image_size(path: Path) -> Tuple[int, int]:
    """Return (width, height) after verifying the file can be decoded."""
    from PIL import Image

    with Image.open(path) as img:
        img.verify()
    with Image.open(path) as img:
        img.load()
        return int(img.width), int(img.height)


def index_images(images_dir: Path) -> Dict[str, Path]:
    """Map lowercase filename stem and lowercase filename -> path."""
    index: Dict[str, Path] = {}
    for entry in sorted(images_dir.iterdir()):
        if not entry.is_file():
            continue
        if entry.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        index.setdefault(entry.name.lower(), entry)
        index.setdefault(entry.stem.lower(), entry)
    return index


def resolve_image(image_id: str, image_index: Dict[str, Path]) -> Optional[Path]:
    key = image_id.strip().lower()
    if not key:
        return None
    if key in image_index:
        return image_index[key]
    for ext in IMAGE_EXTENSIONS:
        candidate = f"{key}{ext}"
        if candidate in image_index:
            return image_index[candidate]
    return None


def parse_label(raw: str) -> int:
    text = str(raw).strip()
    if text == "":
        raise ValueError("empty label")
    value = float(text)
    if value != int(value):
        raise ValueError(f"non-integer label: {raw!r}")
    return int(value)


def label_name(label: int, scheme: str) -> str:
    if scheme == "icdr5":
        return ICDR5_NAMES.get(label, f"Grade {label}")
    return f"label_{label}"


def relative_to_repo(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return os.path.relpath(str(path.resolve()), str(REPO_ROOT))


def read_label_rows(
    csv_path: Path,
    id_column: str,
    label_column: str,
    patient_column: Optional[str],
    eye_column: Optional[str],
) -> List[Dict[str, str]]:
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as fh:
        sample = fh.read(4096)
        fh.seek(0)
        delimiter = ","
        if sample.count("\t") > sample.count(",") and "\t" in sample:
            delimiter = "\t"
        if sample.count(";") > sample.count(",") and ";" in sample:
            delimiter = ";"
        reader = csv.DictReader(fh, delimiter=delimiter)
        fields = reader.fieldnames or []
        missing = [c for c in (id_column, label_column) if c not in fields]
        if missing:
            raise ValueError(
                f"labels CSV is missing required column(s): {missing}; found: {fields}"
            )
        rows: List[Dict[str, str]] = []
        for row in reader:
            entry = {
                "id": (row.get(id_column) or "").strip(),
                "label": (row.get(label_column) or "").strip(),
                "patient_id": ((row.get(patient_column) or "").strip() if patient_column else ""),
                "eye": ((row.get(eye_column) or "").strip() if eye_column else ""),
            }
            if not entry["id"] and not entry["label"]:
                continue
            rows.append(entry)
    return rows


def build_rows(
    dataset: str,
    images_dir: Path,
    labels_csv: Path,
    id_column: str,
    label_column: str,
    partition: str,
    patient_column: Optional[str],
    eye_column: Optional[str],
    source: str,
    scheme: str,
) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """Return (manifest rows, skipped rows)."""
    image_index = index_images(images_dir)
    label_rows = read_label_rows(labels_csv, id_column, label_column, patient_column, eye_column)
    manifest_rows: List[Dict[str, str]] = []
    skipped: List[Dict[str, str]] = []

    seen_ids = set()
    for item in label_rows:
        image_id = item["id"]
        if not image_id:
            skipped.append({"image_id": "", "reason": "empty image id"})
            continue
        if image_id.lower() in seen_ids:
            skipped.append({"image_id": image_id, "reason": "duplicate image id in labels CSV"})
            continue
        seen_ids.add(image_id.lower())

        path = resolve_image(image_id, image_index)
        if path is None:
            skipped.append({"image_id": image_id, "reason": "image file not found"})
            continue
        if path.suffix.lower() not in IMAGE_EXTENSIONS:
            skipped.append({"image_id": image_id, "reason": f"unsupported extension {path.suffix}"})
            continue
        try:
            label = parse_label(item["label"])
        except (TypeError, ValueError) as exc:
            skipped.append({"image_id": image_id, "reason": f"invalid label ({exc})"})
            continue
        if scheme == "icdr5" and label not in ICDR5_GRADES:
            skipped.append({"image_id": image_id, "reason": f"label {label} outside 0-4"})
            continue
        try:
            width, height = image_size(path)
        except Exception as exc:  # unreadable or corrupt image
            skipped.append({"image_id": image_id, "reason": f"cannot decode image ({exc})"})
            continue
        try:
            digest = sha256_file(path)
        except OSError as exc:
            skipped.append({"image_id": image_id, "reason": f"cannot hash file ({exc})"})
            continue

        manifest_rows.append(
            {
                "dataset": dataset,
                "image_id": path.stem,
                "relative_path": relative_to_repo(path),
                "label": str(label),
                "label_name": label_name(label, scheme),
                "partition": partition,
                "patient_id": item["patient_id"],
                "eye": item["eye"],
                "width": str(width),
                "height": str(height),
                "sha256": digest,
                "source": source,
            }
        )

    manifest_rows.sort(key=lambda r: (r["partition"], r["image_id"].lower()))
    return manifest_rows, skipped


def read_manifest(path: Path) -> List[Dict[str, str]]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    with open(path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        return [dict(row) for row in reader if any((v or "").strip() for v in row.values())]


def write_manifest(path: Path, rows: Iterable[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=MANIFEST_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in MANIFEST_FIELDS})


def summarize(dataset_rows: List[Dict[str, str]], skipped: List[Dict[str, str]]) -> Dict[str, object]:
    class_counts: Dict[str, int] = {}
    partitions: Dict[str, int] = {}
    formats: Dict[str, int] = {}
    widths: List[int] = []
    heights: List[int] = []
    hashes: Dict[str, int] = {}
    for row in dataset_rows:
        class_counts[str(row["label"])] = class_counts.get(str(row["label"]), 0) + 1
        partitions[str(row["partition"])] = partitions.get(str(row["partition"]), 0) + 1
        ext = Path(row["relative_path"]).suffix.lower()
        formats[ext] = formats.get(ext, 0) + 1
        try:
            widths.append(int(row["width"]))
            heights.append(int(row["height"]))
        except (TypeError, ValueError):
            pass
        hashes[row["sha256"]] = hashes.get(row["sha256"], 0) + 1

    dup_hashes = {h: c for h, c in hashes.items() if c > 1}
    return {
        "images": len(dataset_rows),
        "class_counts": dict(sorted(class_counts.items(), key=lambda kv: int(kv[0]))),
        "partitions": partitions,
        "image_formats": formats,
        "resolution": {
            "min_width": min(widths) if widths else None,
            "max_width": max(widths) if widths else None,
            "min_height": min(heights) if heights else None,
            "max_height": max(heights) if heights else None,
        },
        "duplicate_sha256_groups": len(dup_hashes),
        "duplicate_sha256_images": sum(dup_hashes.values()),
        "skipped_rows": len(skipped),
        "skipped": skipped[:100],
    }


def update_statistics(path: Path, dataset: str, summary: Dict[str, object], manifest_path: Path) -> Dict[str, object]:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
    else:
        data = {}
    data.setdefault("schema_version", 1)
    data.setdefault("datasets", {})
    entry = data["datasets"].setdefault(dataset, {})
    entry.update(summary)
    entry["status"] = "manifest_built"
    entry["manifest"] = relative_to_repo(manifest_path)
    entry["updated_at"] = now_iso()
    data["generated_at"] = now_iso()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return data


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Build EyeScan dataset manifest rows from a dataset directory and labels CSV.")
    parser.add_argument("--dataset", required=True, help="Dataset key, e.g. APTOS2019, IDRiD, EyePACS, DeepDRiD, Messidor2")
    parser.add_argument("--images-dir", required=True, help="Directory containing the raw images (read only)")
    parser.add_argument("--labels-csv", required=True, help="CSV file with one label per image")
    parser.add_argument("--id-column", default="id_code", help="Labels CSV column holding the image id (default: id_code)")
    parser.add_argument("--label-column", default="diagnosis", help="Labels CSV column holding the DR grade (default: diagnosis)")
    parser.add_argument("--patient-column", default=None, help="Optional labels CSV column holding a patient identifier")
    parser.add_argument("--eye-column", default=None, help="Optional labels CSV column holding the eye side")
    parser.add_argument("--partition", default="train", help="Partition label: train / val / test (default: train)")
    parser.add_argument("--source", default="", help="Provenance text stored on each row, e.g. the download page")
    parser.add_argument("--schema", dest="scheme", default="icdr5", choices=["icdr5", "generic"], help="Label naming scheme (default: icdr5)")
    parser.add_argument("--manifest", default=str(REPO_ROOT / "ml" / "eyescan" / "datasets" / "dataset_manifest.csv"))
    parser.add_argument("--statistics", default=str(REPO_ROOT / "ml" / "eyescan" / "datasets" / "dataset_statistics.json"))
    args = parser.parse_args(argv)

    images_dir = Path(args.images_dir)
    labels_csv = Path(args.labels_csv)
    manifest_path = Path(args.manifest)
    statistics_path = Path(args.statistics)

    if not images_dir.is_dir():
        print(f"ERROR: images directory not found: {images_dir}", file=sys.stderr)
        return 2
    if not labels_csv.is_file():
        print(f"ERROR: labels CSV not found: {labels_csv}", file=sys.stderr)
        return 2

    try:
        new_rows, skipped = build_rows(
            dataset=args.dataset,
            images_dir=images_dir,
            labels_csv=labels_csv,
            id_column=args.id_column,
            label_column=args.label_column,
            partition=args.partition,
            patient_column=args.patient_column,
            eye_column=args.eye_column,
            source=args.source,
            scheme=args.scheme,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if not new_rows:
        print(
            f"ERROR: no manifest rows built for {args.dataset} ({len(skipped)} label rows skipped). "
            "Check --images-dir / --id-column / label CSV.",
            file=sys.stderr,
        )
        for item in skipped[:10]:
            print(f"  skipped: {item}", file=sys.stderr)
        return 2

    existing = [r for r in read_manifest(manifest_path) if r.get("dataset", "").lower() != args.dataset.lower()]
    combined = sorted(existing + new_rows, key=lambda r: (r.get("dataset", ""), r.get("partition", ""), r.get("image_id", "").lower()))
    write_manifest(manifest_path, combined)

    summary = summarize(new_rows, skipped)
    update_statistics(statistics_path, args.dataset, summary, manifest_path)

    print(
        f"Wrote {len(new_rows)} rows for {args.dataset} to {relative_to_repo(manifest_path)} "
        f"({len(skipped)} label rows skipped); statistics updated at {relative_to_repo(statistics_path)}."
    )
    print(f"Class counts: {summary['class_counts']}")
    print(f"Partitions: {summary['partitions']}")
    if skipped:
        print(f"WARNING: {len(skipped)} label rows were skipped (see statistics JSON 'skipped').")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
