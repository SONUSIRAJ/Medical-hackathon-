"""
Tests — Laboratory Intelligence Module (ADITYA).
Synthetic data only; no real patient data.

Covers:
  - LabExtractor: CBC, Glucose/HbA1c, LFT, KFT, Thyroid, Lipid, Vitamins
  - LabExtractor: comparators (<, >), negative values, missing units/ranges
  - LabExtractor: date/ID exclusion, page/line provenance
  - LabValidator: abnormal results retained & flagged, low OCR confidence,
    implausible values, unparseable rejection
  - LabPipeline & API: upload, scan persistence, list, detail, history,
    clinician correction, verification, approval, and RBAC enforcement

Run with:
  .venv/bin/python -m pytest tests/test_lab_report_engine.py -v
"""

import io
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.prescription_scanner.ocr_engine import OCRLine, OCRResult
from app.services.lab_report_scanner.lab_extractor import LabExtractor, ExtractedLabResult
from app.services.lab_report_scanner.lab_validator import LabValidator


# ── 1. LabExtractor Unit Tests ───────────────────────────────────────────── #

class TestLabExtractor(unittest.TestCase):

    def setUp(self):
        self.extractor = LabExtractor()

    def test_extract_common_panels(self):
        lines = [
            OCRLine(text="Laboratory: Apex Diagnostic Centre (Demo)", confidence=0.95, line_id=0),
            OCRLine(text="Collection Date: 21/11/2026", confidence=0.94, line_id=1),
            OCRLine(text="Hemoglobin 11.4 g/dL (12.0 - 16.0)", confidence=0.92, line_id=2),
            OCRLine(text="Fasting Blood Glucose 128 mg/dL Ref: 70 - 100", confidence=0.90, line_id=3),
            OCRLine(text="HbA1c 6.8 % (4.0 - 5.6)", confidence=0.91, line_id=4),
            OCRLine(text="ALT (SGPT) 45 U/L (7 - 56)", confidence=0.89, line_id=5),
            OCRLine(text="Serum Creatinine 1.1 mg/dL (0.6 - 1.3)", confidence=0.93, line_id=6),
            OCRLine(text="TSH 3.2 mIU/mL (0.4 - 4.0)", confidence=0.88, line_id=7),
            OCRLine(text="Total Cholesterol 215 mg/dL (<200)", confidence=0.90, line_id=8),
            OCRLine(text="Vitamin B12 180 pg/mL (200 - 900)", confidence=0.87, line_id=9),
        ]
        results = self.extractor.extract(lines, page_number=1)
        by_name = {r.canonical_name: r for r in results}

        self.assertIn("Hemoglobin", by_name)
        self.assertEqual(by_name["Hemoglobin"].numeric_value, 11.4)
        self.assertEqual(by_name["Hemoglobin"].original_unit, "g/dL")
        self.assertEqual(by_name["Hemoglobin"].reference_low, 12.0)
        self.assertEqual(by_name["Hemoglobin"].reference_high, 16.0)
        self.assertEqual(by_name["Hemoglobin"].collection_date, "21/11/2026")
        self.assertEqual(by_name["Hemoglobin"].lab_name, "Apex Diagnostic Centre (Demo)")
        self.assertEqual(by_name["Hemoglobin"].source_line_id, 2)
        self.assertEqual(by_name["Hemoglobin"].page_number, 1)

        self.assertEqual(by_name["Fasting Glucose"].numeric_value, 128.0)
        self.assertEqual(by_name["Fasting Glucose"].reference_low, 70.0)
        self.assertEqual(by_name["Fasting Glucose"].reference_high, 100.0)

        self.assertEqual(by_name["HbA1c"].numeric_value, 6.8)
        self.assertEqual(by_name["ALT"].numeric_value, 45.0)
        self.assertEqual(by_name["Creatinine"].numeric_value, 1.1)
        self.assertEqual(by_name["TSH"].numeric_value, 3.2)
        self.assertEqual(by_name["Total Cholesterol"].numeric_value, 215.0)
        self.assertEqual(by_name["Vitamin B12"].numeric_value, 180.0)

    def test_comparators_and_negative_values(self):
        lines = [
            OCRLine(text="TSH < 0.05 mIU/mL (0.4 - 4.0)", confidence=0.90, line_id=0),
            OCRLine(text="Triglycerides > 500 mg/dL", confidence=0.88, line_id=1),
            OCRLine(text="Bicarbonate -2.5 mmol/L", confidence=0.85, line_id=2),
        ]
        results = self.extractor.extract(lines)
        by_name = {r.canonical_name: r for r in results}

        self.assertEqual(by_name["TSH"].comparator, "<")
        self.assertEqual(by_name["TSH"].numeric_value, 0.05)
        self.assertEqual(by_name["TSH"].original_value, "0.05")

        self.assertEqual(by_name["Triglycerides"].comparator, ">")
        self.assertEqual(by_name["Triglycerides"].numeric_value, 500.0)
        self.assertIsNone(by_name["Triglycerides"].reference_low)
        self.assertIsNone(by_name["Triglycerides"].reference_high)

        self.assertEqual(by_name["Bicarbonate"].numeric_value, -2.5)

    def test_missing_units_and_ranges_never_guessed(self):
        lines = [
            OCRLine(text="Hemoglobin 13.2", confidence=0.91, line_id=0),
        ]
        results = self.extractor.extract(lines)
        self.assertEqual(len(results), 1)
        self.assertIsNone(results[0].original_unit)
        self.assertIsNone(results[0].reference_low)
        self.assertIsNone(results[0].reference_high)

    def test_excludes_dates_and_large_ids_as_values(self):
        lines = [
            OCRLine(text="Hemoglobin 21/11/2026", confidence=0.95, line_id=0),
            OCRLine(text="Creatinine 987654321", confidence=0.95, line_id=1),
        ]
        results = self.extractor.extract(lines)
        self.assertEqual(len(results), 0)

    def test_low_confidence_flag(self):
        lines = [
            OCRLine(text="Hemoglobin 10.2 g/dL (12.0 - 16.0)", confidence=0.45, line_id=3),
        ]
        results = self.extractor.extract(lines, page_number=2)
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].low_confidence)
        self.assertEqual(results[0].page_number, 2)
        self.assertEqual(results[0].source_line_id, 3)


# ── 2. LabValidator Unit Tests ───────────────────────────────────────────── #

class TestLabValidator(unittest.TestCase):

    def setUp(self):
        self.validator = LabValidator()

    def _make_extracted(self, **kwargs):
        defaults = dict(
            canonical_name="Hemoglobin",
            original_text="Hemoglobin 11.4 g/dL (12.0 - 16.0)",
            original_value="11.4",
            comparator=None,
            numeric_value=11.4,
            original_unit="g/dL",
            reference_low=12.0,
            reference_high=16.0,
            reference_text="12.0 - 16.0",
            source_line_id=0,
            ocr_confidence=0.92,
            page_number=1,
            collection_date="21/11/2026",
            lab_name="Demo Lab",
            low_confidence=False,
        )
        defaults.update(kwargs)
        return ExtractedLabResult(**defaults)

    def test_abnormal_low_is_retained_not_rejected(self):
        item = self._make_extracted(numeric_value=11.4, original_value="11.4")
        res = self.validator.validate([item])
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].validation_status, "valid")
        self.assertTrue(res[0].is_abnormal)
        self.assertEqual(res[0].abnormality_status, "low")
        self.assertTrue(res[0].review_needed)
        self.assertIn("below_reference_range", res[0].review_reasons)

    def test_abnormal_high_is_retained(self):
        item = self._make_extracted(
            canonical_name="Fasting Glucose",
            numeric_value=195.0,
            original_value="195",
            original_unit="mg/dL",
            reference_low=70.0,
            reference_high=100.0,
        )
        res = self.validator.validate([item])
        self.assertEqual(len(res), 1)
        self.assertTrue(res[0].is_abnormal)
        self.assertEqual(res[0].abnormality_status, "high")
        self.assertTrue(res[0].review_needed)

    def test_normal_high_confidence_no_review_needed(self):
        item = self._make_extracted(numeric_value=14.0, original_value="14.0")
        res = self.validator.validate([item])
        self.assertEqual(len(res), 1)
        self.assertFalse(res[0].is_abnormal)
        self.assertEqual(res[0].abnormality_status, "normal")
        self.assertFalse(res[0].review_needed)

    def test_low_ocr_confidence_flagged_separately(self):
        item = self._make_extracted(
            numeric_value=14.0,
            original_value="14.0",
            ocr_confidence=0.40,
            low_confidence=True,
        )
        res = self.validator.validate([item])
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].abnormality_status, "normal")
        self.assertTrue(res[0].low_confidence)
        self.assertTrue(res[0].review_needed)
        self.assertIn("low_ocr_confidence", res[0].review_reasons)

    def test_unparseable_numeric_rejected(self):
        item = self._make_extracted(numeric_value=None, original_value="N/A")
        res = self.validator.validate([item])
        self.assertEqual(len(res), 0)

    def test_comparator_lt_skips_abnormality_and_flags_review(self):
        item = self._make_extracted(
            canonical_name="TSH",
            comparator="<",
            numeric_value=0.05,
            original_value="0.05",
            original_unit="mIU/mL",
            reference_low=0.4,
            reference_high=4.0,
        )
        res = self.validator.validate([item])
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].abnormality_status, "uncertain")
        self.assertTrue(res[0].review_needed)
        self.assertIn("comparator_value", res[0].review_reasons)


# ── 3. API & Persistence Integration Tests ───────────────────────────────── #

class TestLabReportAPI(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from app.main import app
        from app.db.sqlite_db import SubRosaSQLiteDB
        SubRosaSQLiteDB()
        cls.client = TestClient(app)

    def test_full_workflow_scan_review_history_and_rbac(self):
        fake_ocr = OCRResult(
            lines=[
                OCRLine(text="Laboratory: Synthetic Care Lab", confidence=0.96, line_id=0),
                OCRLine(text="Collection Date: 29/11/2026", confidence=0.95, line_id=1),
                OCRLine(text="Hemoglobin 10.8 g/dL (12.0 - 16.0)", confidence=0.93, line_id=2),
                OCRLine(text="HbA1c 6.4 % (4.0 - 5.6)", confidence=0.55, line_id=3),
            ],
            full_text="Laboratory: Synthetic Care Lab\nCollection Date: 29/11/2026\nHemoglobin 10.8 g/dL (12.0 - 16.0)\nHbA1c 6.4 % (4.0 - 5.6)",
            avg_confidence=0.85,
            low_conf_indices=[3],
        )

        with patch("app.services.prescription_scanner.quality.assess_quality", return_value={"passed": True, "final_score": 90.0}), \
             patch("app.services.prescription_scanner.preprocess.preprocess_image", return_value={"preprocessed_path": "/tmp/fake.png"}), \
             patch("app.services.prescription_scanner.ocr_engine.run_ocr", return_value=fake_ocr):

            # 1. Patient uploads a lab report
            res = self.client.post(
                "/api/labs/scan",
                headers={"X-Demo-Role": "patient"},
                files={"file": ("cbc_demo.png", io.BytesIO(b"\x89PNG\r\n\x1a\nfake"), "image/png")},
            )
            self.assertEqual(res.status_code, 201, res.text)
            payload = res.json()
            self.assertEqual(payload["results_count"], 2)
            scan_id = payload["scan_id"]

            # 2. List scans
            list_res = self.client.get("/api/labs/scans", headers={"X-Demo-Role": "patient"})
            self.assertEqual(list_res.status_code, 200)
            scan_ids = [s["id"] for s in list_res.json()["scans"]]
            self.assertIn(scan_id, scan_ids)

            # 3. Get scan detail
            detail_res = self.client.get(f"/api/labs/scans/{scan_id}", headers={"X-Demo-Role": "patient"})
            self.assertEqual(detail_res.status_code, 200)
            results = detail_res.json()["results"]
            self.assertEqual(len(results), 2)
            hb_id = results[0]["id"]

            # 4. Historical trend for Hemoglobin
            hist_res = self.client.get("/api/labs/results/history/Hemoglobin", headers={"X-Demo-Role": "patient"})
            self.assertEqual(hist_res.status_code, 200)
            self.assertGreaterEqual(hist_res.json()["count"], 1)

            # 5. RBAC: patient CANNOT verify a lab result
            rbac_res = self.client.post(
                f"/api/labs/results/{hb_id}/verify",
                headers={"X-Demo-Role": "patient"},
                json={},
            )
            self.assertEqual(rbac_res.status_code, 403)

            # 6. Clinician CAN correct note and verify result
            patch_res = self.client.patch(
                f"/api/labs/results/{hb_id}",
                headers={"X-Demo-Role": "clinician"},
                json={"field_name": "clinician_note", "new_value": "Repeat CBC in 4 weeks", "reason": "Mild anemia"},
            )
            self.assertEqual(patch_res.status_code, 200)

            verify_res = self.client.post(
                f"/api/labs/results/{hb_id}/verify",
                headers={"X-Demo-Role": "clinician"},
                json={"clinician_note": "Confirmed mild low Hb"},
            )
            self.assertEqual(verify_res.status_code, 200)
            self.assertTrue(verify_res.json()["verified"])

            # 7. Clinician approves entire scan
            approve_res = self.client.post(
                f"/api/labs/scans/{scan_id}/approve",
                headers={"X-Demo-Role": "clinician"},
                json={"confirm_uncertain": True, "clinician_note": "Reviewed"},
            )
            self.assertEqual(approve_res.status_code, 200)
            self.assertTrue(approve_res.json()["approved"])


if __name__ == "__main__":
    unittest.main()
