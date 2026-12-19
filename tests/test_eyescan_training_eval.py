"""Unit and smoke tests for the EyeScan training and evaluation pipeline.

All images are tiny synthetic fixtures in temporary folders — test fixtures only,
never clinical data. The smoke tests run one epoch on CPU with pretrained weights
disabled, so nothing is downloaded from the network.
"""

import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
for candidate in (str(ROOT), str(ROOT / "backend")):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from ml.eyescan.evaluation import calibration as calib  # noqa: E402
from ml.eyescan.evaluation import metrics as M  # noqa: E402
from ml.eyescan.evaluation.confusion_matrix import (  # noqa: E402
    confusion_matrix_markdown,
    save_confusion_matrix_figure,
)
from ml.eyescan.evaluation.evaluation_report import (  # noqa: E402
    render_markdown_report,
    write_evaluation_outputs,
)
from ml.eyescan.training import export_model as export_cli  # noqa: E402
from ml.eyescan.training import evaluate as evaluate_cli  # noqa: E402
from ml.eyescan.training import inspect_dataset as inspect_cli  # noqa: E402
from ml.eyescan.training import losses as L  # noqa: E402
from ml.eyescan.training import models as MOD  # noqa: E402
from ml.eyescan.training import splits as S  # noqa: E402
from ml.eyescan.training import train_dr as train_cli  # noqa: E402
from ml.eyescan.training.dataset import ManifestRetinalDataset, rows_for_split  # noqa: E402

MANIFEST_FIELDS = [
    "dataset", "image_id", "relative_path", "label", "label_name", "partition",
    "patient_id", "eye", "width", "height", "sha256", "source",
]


def _make_fixture_image(path: Path, size: int = 96, seed: int = 0, color=(135, 55, 30)) -> Path:
    image = np.zeros((size, size, 3), dtype=np.uint8)
    center = (size // 2, size // 2)
    radius = int(size * 0.40)
    cv2.circle(image, center, radius, color, thickness=-1)
    rng = np.random.default_rng(seed)
    for _ in range(12):
        angle = rng.uniform(0, 2 * np.pi)
        r = rng.uniform(0.1, 0.85) * radius
        cx = int(center[0] + np.cos(angle) * r)
        cy = int(center[1] + np.sin(angle) * r)
        spot = max(1, int(rng.uniform(0.04, 0.09) * radius))
        cv2.circle(
            image, (cx, cy), spot,
            (int(rng.uniform(30, 60)), int(rng.uniform(150, 230)), int(rng.uniform(60, 110))),
            thickness=-1,
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(image).save(path)
    return path


def _write_manifest(path: Path, rows) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in MANIFEST_FIELDS})
    return path


class _TempCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.images_dir = self.tmp / "images"
        self.manifest = self.tmp / "dataset_manifest.csv"

    def tearDown(self):
        self._tmp.cleanup()

    def _make_tiny_dataset(self, dataset="TINY", per_class=4, partition="train"):
        rows = []
        for label in range(5):
            for i in range(per_class):
                image_id = f"{dataset.lower()}_{label}_{i}"
                image_path = _make_fixture_image(self.images_dir / f"{image_id}.png", 96, seed=label * 100 + i)
                rows.append({
                    "dataset": dataset, "image_id": image_id, "relative_path": str(image_path),
                    "label": str(label), "label_name": M.CLASS_NAMES[label], "partition": partition,
                    "source": "unit-test-fixture",
                })
        return rows

    def _write_rows(self, rows, path=None):
        path = path or self.manifest
        existing = []
        if path.exists():
            with open(path, "r", encoding="utf-8", newline="") as fh:
                existing = list(csv.DictReader(fh))
        return _write_manifest(path, existing + rows)


class SplitTests(_TempCase):
    def _seed_split_manifest(self):
        rows = []
        # 10 patients, 2 images each, labels spread over 0-4; plus 2 official test rows.
        for patient_idx in range(10):
            label = patient_idx % 5
            for k in range(2):
                image_id = f"p{patient_idx}_{k}"
                image_path = _make_fixture_image(self.images_dir / f"{image_id}.png", 96, seed=patient_idx * 10 + k)
                rows.append({
                    "dataset": "TINYSPLIT", "image_id": image_id, "relative_path": str(image_path),
                    "label": str(label), "label_name": M.CLASS_NAMES[label], "partition": "train",
                    "patient_id": f"PAT-{patient_idx}",
                })
        for t in range(2):
            image_id = f"test_{t}"
            image_path = _make_fixture_image(self.images_dir / f"{image_id}.png", 96, seed=900 + t)
            rows.append({
                "dataset": "TINYSPLIT", "image_id": image_id, "relative_path": str(image_path),
                "label": str(t), "label_name": M.CLASS_NAMES[t], "partition": "test",
                "patient_id": f"PAT-TEST-{t}",
            })
        _write_manifest(self.manifest, rows)

    def test_grouped_split_keeps_patients_together_and_preserves_test(self):
        self._seed_split_manifest()
        out1 = self.tmp / "splits_a.csv"
        summary = S.build_splits(self.manifest, "TINYSPLIT", out1, seed=7, val_fraction=0.2)
        self.assertTrue(summary["grouped_by_patient"])
        self.assertGreater(summary["split_counts"]["val"], 0)
        self.assertGreater(summary["split_counts"]["train"], 0)
        self.assertEqual(summary["split_counts"]["test"], 2)

        rows = S.read_manifest_rows(out1)
        by_split = {}
        for row in rows:
            by_split.setdefault(row["split"], set()).add(row.get("patient_id", ""))
        train_patients = by_split.get("train", set())
        val_patients = by_split.get("val", set())
        self.assertFalse(train_patients & val_patients, "patient found in both train and val")
        test_rows = [r for r in rows if r["split"] == "test"]
        self.assertEqual({r["image_id"] for r in test_rows}, {"test_0", "test_1"})

    def test_split_is_deterministic_for_same_seed(self):
        self._seed_split_manifest()
        out_a = self.tmp / "a.csv"
        out_b = self.tmp / "b.csv"
        S.build_splits(self.manifest, "TINYSPLIT", out_a, seed=11, val_fraction=0.2)
        S.build_splits(self.manifest, "TINYSPLIT", out_b, seed=11, val_fraction=0.2)
        self.assertEqual(out_a.read_text(), out_b.read_text())

    def test_duplicate_images_stay_in_same_split(self):
        rows = []
        for label in range(5):
            for k in range(4):
                image_id = f"dup_{label}_{k}"
                image_path = _make_fixture_image(self.images_dir / f"{image_id}.png", 96, seed=label * 10 + k)
                shared = "a" * 64 if (label == 0 and k in (0, 1)) else ""
                rows.append({
                    "dataset": "DUPDS", "image_id": image_id, "relative_path": str(image_path),
                    "label": str(label), "label_name": M.CLASS_NAMES[label], "partition": "train",
                    "patient_id": "", "sha256": shared,
                })
        _write_manifest(self.manifest, rows)
        out = self.tmp / "dup_splits.csv"
        summary = S.build_splits(self.manifest, "DUPDS", out, seed=5, val_fraction=0.25)
        self.assertEqual(summary["duplicate_hash_groups_merged"], 1)
        mapping = S.load_split_map(out)
        self.assertEqual(mapping[("DUPDS", "dup_0_0")], mapping[("DUPDS", "dup_0_1")])

    def test_three_way_split_carves_held_out_test(self):
        rows = self._make_tiny_dataset(dataset="TRI", per_class=10, partition="train")
        _write_manifest(self.manifest, rows)
        out = self.tmp / "tri_splits.csv"
        summary = S.build_splits(self.manifest, "TRI", out, seed=9, val_fraction=0.15, test_fraction=0.15)
        self.assertGreater(summary["split_counts"]["test"], 0)
        self.assertGreater(summary["split_counts"]["val"], 0)
        self.assertGreater(summary["split_counts"]["train"], 0)
        self.assertEqual(sum(summary["split_counts"].values()), 50)
        mapping = S.load_split_map(out)
        self.assertEqual(len(mapping), 50)

    def test_official_val_partition_preserved(self):
        rows = self._make_tiny_dataset(dataset="VALDS", per_class=2)
        rows.append({
            "dataset": "VALDS", "image_id": "val_0",
            "relative_path": str(_make_fixture_image(self.images_dir / "val_0.png", 96)),
            "label": "0", "partition": "val",
        })
        _write_manifest(self.manifest, rows)
        out = self.tmp / "splits.csv"
        summary = S.build_splits(self.manifest, "VALDS", out, seed=1, val_fraction=0.2)
        mapping = S.load_split_map(out)
        self.assertEqual(mapping[("VALDS", "val_0")], "val")
        self.assertFalse(summary["grouped_by_patient"])

    def test_unknown_dataset_raises(self):
        self._seed_split_manifest()
        with self.assertRaises(ValueError):
            S.build_splits(self.manifest, "NOPE", self.tmp / "x.csv")

    def test_rows_for_split_manifest_partition_fallback_and_split_csv(self):
        rows = self._make_tiny_dataset(dataset="TINY", per_class=4, partition="train")
        _write_manifest(self.manifest, rows)
        from_csv = rows_for_split(self.manifest, "TINY", "train", None)
        self.assertEqual(len(from_csv), 20)
        out = self.tmp / "splits.csv"
        S.build_splits(self.manifest, "TINY", out, seed=3, val_fraction=0.25)
        train_rows = rows_for_split(self.manifest, "TINY", "train", out)
        val_rows = rows_for_split(self.manifest, "TINY", "val", out)
        self.assertEqual(len(train_rows) + len(val_rows), 20)
        self.assertGreater(len(val_rows), 0)

    def test_split_cli_writes_file(self):
        self._seed_split_manifest()
        out = self.tmp / "cli_splits.csv"
        with contextlib.redirect_stdout(io.StringIO()):
            code = S.main([
                "--manifest", str(self.manifest), "--dataset", "TINYSPLIT",
                "--out", str(out), "--seed", "2", "--val-fraction", "0.2",
            ])
        self.assertEqual(code, 0)
        self.assertTrue(out.is_file())


class MetricTests(unittest.TestCase):
    def test_perfect_predictions(self):
        y = [0, 1, 2, 3, 4] * 3
        probs = np.eye(5)[y]
        result = M.compute_classification_metrics(y, y, probs)
        self.assertAlmostEqual(result["accuracy"], 1.0)
        self.assertAlmostEqual(result["macro_f1"], 1.0)
        self.assertAlmostEqual(result["weighted_f1"], 1.0)
        self.assertAlmostEqual(result["quadratic_weighted_kappa"], 1.0)
        self.assertAlmostEqual(result["macro_auroc_ovr"], 1.0)
        for row in result["per_class"]:
            self.assertAlmostEqual(row["precision"], 1.0)
            self.assertAlmostEqual(row["recall_sensitivity"], 1.0)
            self.assertAlmostEqual(row["specificity"], 1.0)
        self.assertAlmostEqual(result["referable_dr"]["sensitivity"], 1.0)
        self.assertAlmostEqual(result["referable_dr"]["specificity"], 1.0)
        self.assertEqual(np.asarray(result["confusion_matrix"]).sum(), 15)

    def test_imperfect_predictions_known_accuracy_and_cm(self):
        y_true = [0, 1, 2, 3, 4, 0, 2]
        y_pred = [0, 1, 2, 3, 2, 1, 2]
        result = M.compute_classification_metrics(y_true, y_pred)
        self.assertAlmostEqual(result["accuracy"], 5.0 / 7.0)
        cm = np.asarray(result["confusion_matrix"])
        self.assertEqual(cm.shape, (5, 5))
        self.assertEqual(int(cm.sum()), 7)
        self.assertEqual(int(np.trace(cm)), 5)
        self.assertTrue(-1.0 <= result["quadratic_weighted_kappa"] <= 1.0)
        self.assertEqual(len(result["per_class"]), 5)
        for row in result["per_class"]:
            self.assertTrue(0.0 <= row["f1"] <= 1.0)
            self.assertTrue(0.0 <= row["specificity"] <= 1.0)
        # class 4 had one true image predicted as 2 -> recall 0
        self.assertAlmostEqual(result["per_class"][4]["recall_sensitivity"], 0.0)

    def test_missing_class_makes_auroc_none(self):
        y_true = [0, 0, 1, 1, 2, 2]
        y_pred = [0, 1, 1, 1, 2, 2]
        probs = np.eye(5)[y_pred]
        result = M.compute_classification_metrics(y_true, y_pred, probs)
        self.assertIsNone(result.get("macro_auroc_ovr"))

    def test_length_mismatch_raises(self):
        with self.assertRaises(ValueError):
            M.compute_classification_metrics([0, 1], [0])

    def test_qwk_properties(self):
        self.assertAlmostEqual(M.quadratic_weighted_kappa([0, 1, 2, 3, 4], [0, 1, 2, 3, 4]), 1.0)
        self.assertLess(M.quadratic_weighted_kappa([0, 4], [4, 0]), 0.0)

    def test_bootstrap_ci_deterministic_and_shaped(self):
        y_true = [0, 1, 2, 3, 4] * 4
        y_pred = [0, 1, 2, 3, 4, 0, 1, 2, 3, 3, 0, 1, 2, 2, 4, 0, 1, 1, 3, 4]
        a = M.bootstrap_confidence_intervals(y_true, y_pred, num_samples=60, seed=5)
        b = M.bootstrap_confidence_intervals(y_true, y_pred, num_samples=60, seed=5)
        self.assertEqual(a, b)
        for key in ("accuracy", "macro_f1", "quadratic_weighted_kappa", "referable_sensitivity", "referable_specificity"):
            self.assertIn(key, a)
            self.assertLessEqual(a[key]["lower"], a[key]["upper"])
            self.assertEqual(a[key]["num_samples"], 60)
        expected_acc = sum(1 for t, p in zip(y_true, y_pred) if t == p) / len(y_true)
        self.assertAlmostEqual(a["accuracy"]["point"], expected_acc)


class CalibrationTests(unittest.TestCase):
    def test_perfect_calibration_metrics(self):
        y = [0, 1, 2, 3, 4]
        probs = np.eye(5)[y]
        self.assertAlmostEqual(calib.expected_calibration_error(y, probs), 0.0)
        self.assertAlmostEqual(calib.brier_score(y, probs), 0.0)
        curve = calib.reliability_curve(y, probs, n_bins=5)
        self.assertEqual(sum(item["count"] for item in curve), len(y))

    def test_overconfident_wrong_predictions_have_high_ece(self):
        y = [1, 1, 1]
        probs = [[0.99, 0.01, 0.0, 0.0, 0.0]] * 3
        self.assertGreater(calib.expected_calibration_error(y, probs), 0.9)
        self.assertGreater(calib.brier_score(y, probs), 1.5)

    def test_temperature_scaling_reduces_nll_and_validates(self):
        rng = np.random.default_rng(0)
        z = rng.normal(scale=4.0, size=(80, 5))
        y = rng.integers(0, 5, size=80)
        nll_before = calib._nll(z, y)
        temperature = calib.fit_temperature(z, y)
        self.assertGreaterEqual(temperature, 0.05)
        self.assertLessEqual(temperature, 20.0)
        nll_after = calib._nll(z / temperature, y)
        self.assertLessEqual(nll_after, nll_before + 1e-6)
        probs = calib.apply_temperature(z[:3], temperature)
        self.assertTrue(np.allclose(probs.sum(axis=1), 1.0))
        with self.assertRaises(ValueError):
            calib.apply_temperature(z, 0)
        with self.assertRaises(ValueError):
            calib.fit_temperature(z, y[:3])

    def test_calibration_summary_keys(self):
        y = [0, 1, 2, 3, 4]
        probs = np.eye(5)[y] * 0.9 + 0.02
        summary = calib.calibration_summary(y, probs, n_bins=4)
        self.assertEqual(
            set(summary),
            {"expected_calibration_error", "brier_score", "n_bins", "reliability_curve"},
        )
        self.assertEqual(len(summary["reliability_curve"]), 4)


class ReportAndFigureTests(unittest.TestCase):
    def test_confusion_matrix_markdown_and_figure(self):
        cm = [[10, 1, 0, 0, 0], [2, 8, 1, 0, 0], [0, 1, 9, 1, 0], [0, 0, 1, 7, 2], [0, 0, 0, 2, 8]]
        table = confusion_matrix_markdown(cm)
        self.assertIn("| True \\ Predicted |", table)
        self.assertIn("Severe NPDR", table)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cm.png"
            save_confusion_matrix_figure(cm, out, normalize=False, title="test")
            self.assertTrue(out.is_file())
            self.assertGreater(out.stat().st_size, 500)
            out_norm = Path(tmp) / "cm_norm.png"
            save_confusion_matrix_figure(cm, out_norm, normalize=True, title="test norm")
            self.assertTrue(out_norm.is_file())

    def test_markdown_report_and_json_outputs(self):
        y_true = [0, 1, 2, 3, 4] * 3
        y_pred = [0, 1, 2, 3, 3, 0, 1, 2, 3, 4, 0, 1, 2, 3, 4]
        probs = np.eye(5)[y_pred]
        metrics = M.compute_classification_metrics(y_true, y_pred, probs)
        ci = M.bootstrap_confidence_intervals(y_true, y_pred, num_samples=40, seed=1)
        calibration = calib.calibration_summary(y_true, probs, n_bins=5)
        failures = [
            {"image_id": "img_x", "true_label": 4, "true_name": "PDR", "pred_label": 3, "pred_name": "Severe NPDR", "confidence": 0.88}
        ]
        md = render_markdown_report(
            meta={"checkpoint": "best.pt", "dataset": "TINY", "split": "val", "n_images": 15},
            metrics=metrics, confidence_intervals=ci, calibration=calibration,
            failure_cases=failures, warnings=["small sample warning"],
        )
        self.assertIn("# EyeScan evaluation report", md)
        self.assertIn("## Per-class performance", md)
        self.assertIn("## Calibration", md)
        self.assertIn("img_x", md)
        self.assertIn("small sample warning", md)
        self.assertIn("not a clinically approved diagnostic system", md)

        with tempfile.TemporaryDirectory() as tmp:
            outputs = write_evaluation_outputs(
                tmp, meta={"dataset": "TINY"}, metrics=metrics, confidence_intervals=ci,
                calibration=calibration, failure_cases=failures, warnings=[],
            )
            payload = json.loads(Path(outputs["metrics_json"]).read_text())
            self.assertEqual(payload["metrics"]["accuracy"], metrics["accuracy"])
            self.assertTrue(Path(outputs["report_markdown"]).is_file())


class ModelAndLossTests(unittest.TestCase):
    def test_build_model_forward_and_device(self):
        import torch

        model = MOD.build_model("efficientnet_b0", num_classes=5, pretrained=False)
        output = model(torch.randn(2, 3, 64, 64))
        self.assertEqual(tuple(output.shape), (2, 5))
        self.assertGreater(MOD.count_parameters(model), 1_000_000)
        self.assertEqual(str(MOD.select_device("cpu")), "cpu")
        self.assertIn(str(MOD.select_device("auto")), {"cpu", "cuda", "mps"})
        with self.assertRaises(ValueError):
            MOD.build_model("not_a_model", pretrained=False)

    def test_class_weights_and_losses(self):
        import torch

        weights = L.compute_class_weights([0, 0, 0, 0, 1], num_classes=5)
        self.assertEqual(weights.shape, (5,))
        self.assertGreater(float(weights[1]), float(weights[0]))
        self.assertTrue(torch.isfinite(weights).all())

        logits = torch.randn(6, 5)
        targets = torch.tensor([0, 1, 2, 3, 4, 0])
        ce = torch.nn.CrossEntropyLoss()(logits, targets)
        focal0 = L.FocalLoss(gamma=0.0)(logits, targets)
        focal2 = L.FocalLoss(gamma=2.0)(logits, targets)
        self.assertTrue(torch.allclose(ce, focal0, atol=1e-6))
        self.assertTrue(torch.isfinite(focal2))
        weighted = L.build_loss("weighted_ce", weights)(logits, targets)
        self.assertTrue(torch.isfinite(weighted))
        focal_weighted = L.build_loss("focal", weights, gamma=2.0)(logits, targets)
        self.assertTrue(torch.isfinite(focal_weighted))
        with self.assertRaises(ValueError):
            L.build_loss("unknown")


class DatasetAndPipelineSmokeTests(_TempCase):
    def setUp(self):
        super().setUp()
        rows = self._make_tiny_dataset(dataset="TINY", per_class=4, partition="train")
        _write_manifest(self.manifest, rows)
        self.split_csv = self.tmp / "splits.csv"
        S.build_splits(self.manifest, "TINY", self.split_csv, seed=3, val_fraction=0.25)

    def test_dataset_item_shapes_augmentation_and_determinism(self):
        rows = rows_for_split(self.manifest, "TINY", "train", self.split_csv)
        ds = ManifestRetinalDataset(rows, image_size=64, augment=False, seed=5)
        self.assertEqual(len(ds), len(rows))
        item = ds[0]
        self.assertEqual(tuple(item["image"].shape), (3, 64, 64))
        self.assertEqual(str(item["image"].dtype), "torch.float32")
        self.assertIsInstance(item["label"], int)
        self.assertIn("image_id", item)
        self.assertIn(item["quality_result"], ("GOOD_QUALITY", "RECAPTURE_REQUIRED", "UNGRADABLE"))

        ds_aug = ManifestRetinalDataset(rows, image_size=64, augment=True, seed=5)
        first = ds_aug[0]["image"]
        second = ds_aug[0]["image"]
        self.assertTrue(bool((first == second).all()))
        ds_aug.set_epoch(1)
        third = ds_aug[0]["image"]
        self.assertEqual(tuple(third.shape), (3, 64, 64))

    def test_dataset_cache_roundtrip_matches_uncached(self):
        rows = rows_for_split(self.manifest, "TINY", "train", self.split_csv)
        plain = ManifestRetinalDataset(rows, image_size=64, augment=False, seed=5)
        cached = ManifestRetinalDataset(rows, image_size=64, augment=False, seed=5, cache_dir=self.tmp / "cache")
        first_plain = plain[0]["image"]
        first_cached = cached[0]["image"]  # computes preprocessing and writes the cache entry
        self.assertTrue(bool((first_plain == first_cached).all()))
        cache_path = cached.cache_path(rows[0])
        self.assertTrue(cache_path.is_file())
        second_cached = cached[0]["image"]  # read back from the cache
        self.assertTrue(bool((first_plain == second_cached).all()))
        self.assertIn(cached[0]["quality_result"], ("GOOD_QUALITY", "RECAPTURE_REQUIRED", "UNGRADABLE"))

    def test_build_cache_cli_precomputes_entries(self):
        from ml.eyescan.training import build_cache as BC

        out = self.tmp / "cache_cli"
        with contextlib.redirect_stdout(io.StringIO()):
            code = BC.main([
                "--manifest", str(self.manifest), "--dataset", "TINY", "--out", str(out),
                "--image-size", "64", "--workers", "1",
            ])
        self.assertEqual(code, 0)
        self.assertEqual(len(list((out / "TINY").glob("*_64.npz"))), 20)

    def test_train_smoke_and_evaluate_and_export(self):
        run_dir = self.tmp / "run"
        with contextlib.redirect_stdout(io.StringIO()):
            code = train_cli.main([
                "--manifest", str(self.manifest), "--dataset", "TINY",
                "--split-csv", str(self.split_csv), "--arch", "efficientnet_b0",
                "--epochs", "1", "--batch-size", "4", "--image-size", "64",
                "--device", "cpu", "--seed", "11", "--output-dir", str(run_dir),
                "--no-pretrained", "--loss", "weighted_ce", "--early-stopping-patience", "1",
            ])
        self.assertEqual(code, 0)
        for name in ("config.json", "history.json", "best.pt", "best_val_metrics.json"):
            self.assertTrue((run_dir / name).is_file(), f"missing {name}")
        config = json.loads((run_dir / "config.json").read_text())
        self.assertEqual(config["train_rows"] + config["val_rows"], 20)
        self.assertEqual(len(config["preprocessing_hash"]), 64)
        history = json.loads((run_dir / "history.json").read_text())
        self.assertEqual(len(history["history"]), 1)
        self.assertGreaterEqual(history["best_epoch"], 1)

        eval_dir = self.tmp / "eval"
        with contextlib.redirect_stdout(io.StringIO()):
            eval_code = evaluate_cli.main([
                "--checkpoint", str(run_dir / "best.pt"), "--manifest", str(self.manifest),
                "--dataset", "TINY", "--split", "val", "--split-csv", str(self.split_csv),
                "--output-dir", str(eval_dir), "--device", "cpu", "--seed", "2",
                "--bootstrap-samples", "20",
            ])
        self.assertEqual(eval_code, 0)
        self.assertTrue((eval_dir / "metrics.json").is_file())
        self.assertTrue((eval_dir / "evaluation_summary.md").is_file())
        self.assertTrue((eval_dir / "confusion_matrix.png").is_file())
        payload = json.loads((eval_dir / "metrics.json").read_text())
        self.assertIn("accuracy", payload["metrics"])
        self.assertEqual(payload["meta"]["split"], "val")
        self.assertEqual(payload["meta"]["architecture"], "efficientnet_b0")

        export_dir = self.tmp / "models"
        with contextlib.redirect_stdout(io.StringIO()):
            export_code = export_cli.main([
                "--checkpoint", str(run_dir / "best.pt"),
                "--output-dir", str(export_dir), "--version", "test",
            ])
        self.assertEqual(export_code, 0)
        self.assertTrue((export_dir / "test" / "dr_efficientnet_b0.pt").is_file())
        card = json.loads((export_dir / "test" / "model_card.json").read_text())
        self.assertEqual(card["num_classes"], 5)
        self.assertIn("research prototype", card["status"])

    def test_inspect_dataset_outputs_counts(self):
        from contextlib import redirect_stdout

        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = inspect_cli.main(["--manifest", str(self.manifest)])
        self.assertEqual(code, 0)
        self.assertIn("TINY", buffer.getvalue())
        summary = inspect_cli.summarize(self.manifest)
        self.assertEqual(summary["rows"], 20)
        self.assertEqual(summary["datasets"]["TINY"]["labels"]["0"], 4)


if __name__ == "__main__":
    unittest.main()
