"""Unit tests for the EyeScan dataset manifest tools (ml/eyescan/tools)."""

import contextlib
import csv
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "ml" / "eyescan" / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import build_manifest  # noqa: E402
import validate_dataset  # noqa: E402


def _make_image(path: Path, size=(64, 48), color=(120, 60, 20)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


def _write_csv(path: Path, fieldnames, rows) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


class _TempCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.images_dir = self.tmp / "raw" / "APTOS2019" / "train_images"
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.labels_csv = self.tmp / "raw" / "APTOS2019" / "train.csv"
        self.manifest = self.tmp / "dataset_manifest.csv"
        self.statistics = self.tmp / "dataset_statistics.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _build_args(self, dataset="APTOS2019", partition="train", extra=None):
        args = [
            "--dataset", dataset,
            "--images-dir", str(self.images_dir),
            "--labels-csv", str(self.labels_csv),
            "--id-column", "id_code",
            "--label-column", "diagnosis",
            "--partition", partition,
            "--source", "unit-test",
            "--manifest", str(self.manifest),
            "--statistics", str(self.statistics),
        ]
        return args + list(extra or [])

    def _build(self, dataset="APTOS2019", partition="train", extra=None):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return build_manifest.main(self._build_args(dataset=dataset, partition=partition, extra=extra))

    def _validate(self, dataset="APTOS2019", extra_args=None, build_first=True):
        if build_first and not self.manifest.exists():
            self._build(dataset=dataset)
        argv = [
            "--manifest", str(self.manifest),
            "--root", str(self.tmp),
            "--dataset", dataset,
        ] + (extra_args or [])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = validate_dataset.main(argv)
        return code, buf.getvalue()


class BuildManifestTests(_TempCase):
    def test_build_manifest_writes_rows_and_statistics(self):
        img1 = _make_image(self.images_dir / "img001.png")
        img2 = _make_image(self.images_dir / "img002.png", size=(80, 60))
        _write_csv(
            self.labels_csv,
            ["id_code", "diagnosis"],
            [{"id_code": "img001", "diagnosis": 0}, {"id_code": "img002", "diagnosis": 4}],
        )

        code = self._build()
        self.assertEqual(code, 0)

        with open(self.manifest, "r", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(rows), 2)
        self.assertEqual(list(rows[0].keys()), build_manifest.MANIFEST_FIELDS)
        by_id = {r["image_id"]: r for r in rows}
        self.assertEqual(by_id["img001"]["label"], "0")
        self.assertEqual(by_id["img001"]["label_name"], "No DR")
        self.assertEqual(by_id["img002"]["label_name"], "PDR")
        self.assertEqual(by_id["img001"]["width"], "64")
        self.assertEqual(by_id["img001"]["height"], "48")
        self.assertEqual(by_id["img002"]["width"], "80")
        self.assertEqual(by_id["img001"]["sha256"], hashlib.sha256(img1.read_bytes()).hexdigest())
        self.assertEqual(by_id["img002"]["sha256"], hashlib.sha256(img2.read_bytes()).hexdigest())
        self.assertEqual(by_id["img001"]["partition"], "train")
        self.assertEqual(by_id["img001"]["source"], "unit-test")

        stats = json.loads(self.statistics.read_text(encoding="utf-8"))
        entry = stats["datasets"]["APTOS2019"]
        self.assertEqual(entry["images"], 2)
        self.assertEqual(entry["class_counts"], {"0": 1, "4": 1})
        self.assertEqual(entry["partitions"], {"train": 2})
        self.assertEqual(entry["duplicate_sha256_groups"], 0)

    def test_build_manifest_skips_missing_images_and_reports(self):
        _make_image(self.images_dir / "a.png")
        _write_csv(
            self.labels_csv,
            ["id_code", "diagnosis"],
            [
                {"id_code": "a", "diagnosis": 1},
                {"id_code": "b_missing", "diagnosis": 2},
            ],
        )
        code = self._build()
        self.assertEqual(code, 0)
        stats = json.loads(self.statistics.read_text(encoding="utf-8"))
        entry = stats["datasets"]["APTOS2019"]
        self.assertEqual(entry["images"], 1)
        self.assertEqual(entry["skipped_rows"], 1)
        self.assertEqual(entry["skipped"][0]["image_id"], "b_missing")
        self.assertIn("not found", entry["skipped"][0]["reason"])

    def test_build_manifest_fails_on_missing_label_column(self):
        _make_image(self.images_dir / "a.png")
        _write_csv(self.labels_csv, ["id_code", "grade"], [{"id_code": "a", "grade": 1}])
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            code = build_manifest.main(self._build_args())
        self.assertEqual(code, 2)

    def test_build_manifest_keeps_other_datasets_when_run_again(self):
        _make_image(self.images_dir / "a.png")
        _write_csv(self.labels_csv, ["id_code", "diagnosis"], [{"id_code": "a", "diagnosis": 0}])
        self.assertEqual(self._build(dataset="APTOS2019"), 0)

        other_dir = self.tmp / "raw" / "IDRiD" / "images"
        _make_image(other_dir / "i1.png")
        labels2 = self.tmp / "raw" / "IDRiD" / "labels.csv"
        _write_csv(labels2, ["id_code", "diagnosis"], [{"id_code": "i1", "diagnosis": 3}])
        argv = [
            "--dataset", "IDRiD",
            "--images-dir", str(other_dir),
            "--labels-csv", str(labels2),
            "--id-column", "id_code", "--label-column", "diagnosis",
            "--partition", "train",
            "--manifest", str(self.manifest),
            "--statistics", str(self.statistics),
        ]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(build_manifest.main(argv), 0)

        with open(self.manifest, "r", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual({r["dataset"] for r in rows}, {"APTOS2019", "IDRiD"})
        stats = json.loads(self.statistics.read_text(encoding="utf-8"))
        self.assertEqual(set(stats["datasets"].keys()), {"APTOS2019", "IDRiD"})

    def test_build_manifest_accepts_ids_with_extension_and_patient_eye_columns(self):
        _make_image(self.images_dir / "IDRiD_010.jpg")
        _write_csv(
            self.labels_csv,
            ["Image name", "Retinopathy grade", "Patient", "Eye"],
            [{"Image name": "IDRiD_010.jpg", "Retinopathy grade": "2", "Patient": "P01", "Eye": "R"}],
        )
        argv = [
            "--dataset", "IDRiD",
            "--images-dir", str(self.images_dir),
            "--labels-csv", str(self.labels_csv),
            "--id-column", "Image name", "--label-column", "Retinopathy grade",
            "--patient-column", "Patient", "--eye-column", "Eye",
            "--partition", "train",
            "--manifest", str(self.manifest),
            "--statistics", str(self.statistics),
        ]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(build_manifest.main(argv), 0)
        with open(self.manifest, "r", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(rows[0]["image_id"], "IDRiD_010")
        self.assertEqual(rows[0]["patient_id"], "P01")
        self.assertEqual(rows[0]["eye"], "R")
        self.assertEqual(rows[0]["label_name"], "Moderate NPDR")


class ValidateDatasetTests(_TempCase):
    def _seed(self, rows=None):
        _make_image(self.images_dir / "a.png")
        _make_image(self.images_dir / "b.png", color=(10, 200, 10))
        _write_csv(
            self.labels_csv,
            ["id_code", "diagnosis"],
            rows or [{"id_code": "a", "diagnosis": 1}, {"id_code": "b", "diagnosis": 2}],
        )
        self.assertEqual(self._build(), 0)

    def test_validate_valid_manifest_passes(self):
        self._seed()
        code, out = self._validate()
        self.assertEqual(code, 0)
        self.assertIn("OK", out)
        report = validate_dataset.validate(self.manifest, dataset="APTOS2019", root=self.tmp)
        self.assertTrue(report["ok"])
        self.assertEqual(report["rows"], 2)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["summary"]["label_counts"], {"1": 1, "2": 1})

    def test_validate_detects_missing_file(self):
        self._seed()
        text = self.manifest.read_text(encoding="utf-8")
        text = text.replace("a.png", "gone.png")
        self.manifest.write_text(text, encoding="utf-8")
        report = validate_dataset.validate(self.manifest, dataset="APTOS2019", root=self.tmp)
        self.assertFalse(report["ok"])
        checks = {e["check"] for e in report["errors"]}
        self.assertIn("file_missing", checks)
        code, _ = self._validate(build_first=False)
        self.assertEqual(code, 1)

    def test_validate_detects_hash_mismatch(self):
        self._seed()
        rows = validate_dataset.load_manifest(self.manifest)[0]
        bad = "0" * 64
        for row in rows:
            row["sha256"] = bad
        with open(self.manifest, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=build_manifest.MANIFEST_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        report = validate_dataset.validate(self.manifest, dataset="APTOS2019", root=self.tmp)
        checks = _checks(report)
        self.assertIn("sha256", checks)
        # --no-hash skips the hash check
        report2 = validate_dataset.validate(self.manifest, dataset="APTOS2019", root=self.tmp, check_hash=False)
        self.assertNotIn("sha256", _checks(report2))

    def test_validate_detects_label_out_of_range(self):
        self._seed()
        rows = validate_dataset.load_manifest(self.manifest)[0]
        rows[0]["label"] = "9"
        with open(self.manifest, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=build_manifest.MANIFEST_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        report = validate_dataset.validate(self.manifest, dataset="APTOS2019", root=self.tmp)
        self.assertIn("label_range", _checks(report))

    def test_validate_detects_patient_leakage(self):
        _make_image(self.images_dir / "p1.png")
        _make_image(self.images_dir / "p2.png", color=(0, 0, 255))
        _make_image(self.images_dir / "p3.png", color=(1, 2, 3))
        _write_csv(
            self.labels_csv,
            ["id_code", "diagnosis", "patient"],
            [
                {"id_code": "p1", "diagnosis": 0, "patient": "PAT1"},
                {"id_code": "p2", "diagnosis": 1, "patient": "PAT1"},
                {"id_code": "p3", "diagnosis": 0, "patient": "PAT2"},
            ],
        )
        self.assertEqual(self._build(extra=["--patient-column", "patient"]), 0)
        # put p1 and p2 rows in different partitions
        rows = validate_dataset.load_manifest(self.manifest)[0]
        rows[0]["partition"] = "train"
        rows[1]["partition"] = "test"
        with open(self.manifest, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=build_manifest.MANIFEST_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        report = validate_dataset.validate(self.manifest, dataset="APTOS2019", root=self.tmp)
        self.assertIn("patient_leakage", _checks(report))

    def test_validate_detects_duplicate_content_across_partitions(self):
        _make_image(self.images_dir / "x1.png")
        _make_image(self.images_dir / "x2.png")
        # identical content
        (self.images_dir / "x2.png").write_bytes((self.images_dir / "x1.png").read_bytes())
        _write_csv(
            self.labels_csv,
            ["id_code", "diagnosis"],
            [{"id_code": "x1", "diagnosis": 0}, {"id_code": "x2", "diagnosis": 1}],
        )
        self.assertEqual(self._build(), 0)
        rows = validate_dataset.load_manifest(self.manifest)[0]
        rows[0]["partition"] = "train"
        rows[1]["partition"] = "test"
        with open(self.manifest, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=build_manifest.MANIFEST_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        report = validate_dataset.validate(self.manifest, dataset="APTOS2019", root=self.tmp)
        self.assertIn("duplicate_hash_across_partitions", _checks(report))

    def test_validate_warns_on_unmanifested_files_and_strict_fails(self):
        self._seed()
        _make_image(self.images_dir / "extra_unlisted.png", color=(9, 9, 9))
        report = validate_dataset.validate(
            self.manifest, dataset="APTOS2019", root=self.tmp, scan_dir=self.images_dir
        )
        self.assertTrue(report["ok"])
        self.assertIn("unmanifested_files", _checks(report, key="warnings"))
        code, _ = self._validate(extra_args=["--scan-dir", str(self.images_dir), "--strict"], build_first=False)
        self.assertEqual(code, 1)

    def test_validate_fails_for_unknown_dataset(self):
        self._seed()
        report = validate_dataset.validate(self.manifest, dataset="NOT_A_DATASET", root=self.tmp)
        self.assertFalse(report["ok"])
        self.assertEqual(report["errors"][0]["check"], "manifest")

    def test_validate_json_out_writes_report(self):
        self._seed()
        out = self.tmp / "eval" / "report.json"
        code, _ = self._validate(extra_args=["--json-out", str(out)], build_first=False)
        self.assertEqual(code, 0)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertTrue(data["ok"])
        self.assertEqual(data["rows"], 2)


def _checks(report, key="errors"):
    return {e.get("check") for e in report.get(key, [])}


if __name__ == "__main__":
    unittest.main()
