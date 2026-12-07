"""
Tests — Prescription Scanner & Medicine Intelligence Module
SUB ROSA ADITYA — Synthetic data only, no real patient data.

Covers:
  - Quality scorer (bypass when cv2 absent)
  - Preprocessing (Pillow path)
  - Drug matcher (normalize + fuzzy match from catalog)
  - Confidence scorer (deterministic output)
  - Database schema (new tables created)
  - API endpoints (scan upload, list, patch, verify)

Run with:
  .venv/bin/python -m pytest tests/test_prescription_scanner.py -v
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


# ── 1. Quality Scorer ────────────────────────────────────────────────────── #

class TestQualityScorer(unittest.TestCase):

    def test_bypass_when_cv2_absent(self):
        """Quality scorer must return passed=False, quality_verified=False, final_score=None without OpenCV."""
        with patch.dict("sys.modules", {"cv2": None}):
            import importlib
            import app.services.prescription_scanner.quality as q_mod
            importlib.reload(q_mod)

            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
                f.write(b"fake")
                tmp = f.name
            try:
                result = q_mod.assess_quality(tmp)
            finally:
                os.unlink(tmp)

        self.assertIsNone(result["final_score"])
        self.assertFalse(result["passed"])
        self.assertFalse(result["quality_verified"])
        self.assertEqual(result["status"], "quality_check_unavailable")

    def test_guidance_good_image(self):
        from app.services.prescription_scanner.quality import _guidance
        msg = _guidance(90, 90, 90, 100, 1200)
        self.assertEqual(msg, "Good image quality.")

    def test_guidance_blurry(self):
        from app.services.prescription_scanner.quality import _guidance
        msg = _guidance(42, 20, 90, 100, 1200)
        self.assertIn("blurry", msg)

    def test_guidance_tiny_resolution(self):
        from app.services.prescription_scanner.quality import _guidance
        msg = _guidance(0, 0, 50, 0, 100)
        self.assertIn("resolution", msg)

    def test_brightness_calibration_white_dark_overexposed(self):
        """White-paper images pass; dark and overexposed images are flagged accurately."""
        from PIL import Image, ImageDraw
        from app.services.prescription_scanner.quality import assess_quality
        with tempfile.TemporaryDirectory() as tmpdir:
            # 1. White-paper prescription (~248 mean brightness)
            p_white = Path(tmpdir) / "white.png"
            img_w = Image.new("RGB", (900, 600), (250, 250, 250))
            d = ImageDraw.Draw(img_w)
            d.text((50, 50), "Tab. Paracetamol 500 mg BD x 5 days", fill=(10, 10, 10))
            img_w.save(p_white)
            q_white = assess_quality(str(p_white))

            # 2. Dark image (~45 mean brightness)
            p_dark = Path(tmpdir) / "dark.png"
            img_d = Image.new("RGB", (900, 600), (45, 45, 45))
            img_d.save(p_dark)
            q_dark = assess_quality(str(p_dark))

            # 3. Overexposed image (~255 mean brightness)
            p_over = Path(tmpdir) / "over.png"
            img_o = Image.new("RGB", (900, 600), (255, 255, 255))
            img_o.save(p_over)
            q_over = assess_quality(str(p_over))

        self.assertGreaterEqual(q_white["brightness_score"], 90.0)
        self.assertLess(q_dark["brightness_score"], 30.0)
        self.assertFalse(q_dark["passed"])
        self.assertIn("too dark", q_dark["guidance"])
        self.assertLess(q_over["brightness_score"], 40.0)
        self.assertIn("overexposed", q_over["guidance"])

    def test_low_contrast_and_cache_immutability(self):
        """Low-contrast images are rejected; cached quality dicts cannot be mutated."""
        from PIL import Image
        from app.services.prescription_scanner.quality import assess_quality
        with tempfile.TemporaryDirectory() as tmpdir:
            p_flat = Path(tmpdir) / "flat.png"
            Image.new("RGB", (900, 600), (180, 180, 180)).save(p_flat)
            q1 = assess_quality(str(p_flat))
            q1["passed"] = True  # Attempt mutation of returned dict
            q2 = assess_quality(str(p_flat))

        self.assertLess(q2["contrast_score"], 20.0)
        self.assertFalse(q2["passed"])
        self.assertIn("contrast", q2["guidance"])


# ── 2. Drug Name Normalisation ────────────────────────────────────────────── #

class TestDrugMatcher(unittest.TestCase):

    def test_normalise_prefix_tab(self):
        from app.services.prescription_scanner.drug_matcher import normalize_drug_name
        self.assertEqual(normalize_drug_name("Tab. Paracetamol 500 mg"), "Paracetamol")

    def test_normalise_prefix_syp(self):
        from app.services.prescription_scanner.drug_matcher import normalize_drug_name
        self.assertEqual(normalize_drug_name("Syp. Amoxicillin 250 mg/5 mL"), "Amoxicillin")

    def test_normalise_capsule(self):
        from app.services.prescription_scanner.drug_matcher import normalize_drug_name
        result = normalize_drug_name("Cap. Omeprazole 20mg")
        self.assertIn("Omeprazole", result)

    def test_match_exact_no_rapidfuzz(self):
        """match_drug must return UNVERIFIED_NAME when rapidfuzz is absent."""
        with patch.dict("sys.modules", {"rapidfuzz": None, "rapidfuzz.fuzz": None,
                                        "rapidfuzz.process": None}):
            import importlib
            import app.services.prescription_scanner.drug_matcher as dm
            importlib.reload(dm)
            result = dm.match_drug("Paracetamol", Path("/nonexistent.db"))
        self.assertEqual(result.safety_flag, "UNVERIFIED_NAME")
        self.assertEqual(result.catalog_match_status, "unverified_name")
        self.assertEqual(result.clinical_verification_status, "pending_clinician_verification")

    def test_exact_catalog_match_never_auto_verifies_clinical_item(self):
        """A 1.000 medicine catalog match must NOT auto-verify clinical prescription fields."""
        from app.db.sqlite_db import SubRosaSQLiteDB
        from app.services.prescription_scanner.drug_matcher import match_drug
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "match_safety.db"
            SubRosaSQLiteDB(db_path=db_path)
            res = match_drug("Tab. Paracetamol 500 mg", db_path)
        self.assertIsNotNone(res.best_match)
        self.assertEqual(res.best_match.generic_name, "Paracetamol")
        self.assertEqual(res.catalog_match_status, "exact_catalog_match")
        self.assertEqual(res.clinical_verification_status, "pending_clinician_verification")

    def test_normalize_clears_brackets(self):
        from app.services.prescription_scanner.drug_matcher import normalize_drug_name
        self.assertEqual(normalize_drug_name("Metformin (Glucophage)"), "Metformin")


# ── 3. Confidence Scorer ──────────────────────────────────────────────────── #

class TestConfidenceScorer(unittest.TestCase):

    def test_high_confidence_all_good(self):
        from app.services.prescription_scanner.confidence import score_item
        result = score_item(
            ocr_confidence=0.95,
            drug_match_score=0.98,
            drug_match_type="exact",
            ocr_text="Metformin",
            llm_name="Metformin",
            strength="500 mg",
            frequency="OD",
            formulation="Tablet",
        )
        self.assertEqual(result.level, "high")
        self.assertGreaterEqual(result.overall, 0.85)

    def test_low_confidence_unverified(self):
        from app.services.prescription_scanner.confidence import score_item
        result = score_item(
            ocr_confidence=0.20,
            drug_match_score=0.0,
            drug_match_type="none",
            ocr_text="???",
            llm_name="unclear",
            strength="",
            frequency="",
            formulation="",
        )
        self.assertEqual(result.level, "low")
        self.assertIn("UNVERIFIED_NAME", result.safety_flags)
        self.assertIn("REQUIRES_CLINICIAN_VERIFICATION", result.safety_flags)

    def test_missing_strength_flagged(self):
        from app.services.prescription_scanner.confidence import score_item
        result = score_item(
            ocr_confidence=0.80,
            drug_match_score=0.90,
            drug_match_type="exact",
            ocr_text="Paracetamol",
            llm_name="Paracetamol",
            strength="",
            frequency="OD",
            formulation="Tablet",
        )
        self.assertIn("MISSING_OR_INVALID_STRENGTH", result.safety_flags)

    def test_breakdown_keys_present(self):
        from app.services.prescription_scanner.confidence import score_item
        result = score_item(0.8, 0.9, "exact", "Amox", "Amox", "500 mg", "BD", "Capsule")
        for key in ("ocr_confidence", "drug_db_match", "ocr_llm_agreement", "rx_format"):
            self.assertIn(key, result.breakdown)

    def test_overall_capped_at_1(self):
        from app.services.prescription_scanner.confidence import score_item
        result = score_item(1.0, 1.0, "exact", "X", "X", "500 mg", "OD", "Tablet")
        self.assertLessEqual(result.overall, 1.0)


# ── 4. Database Schema ────────────────────────────────────────────────────── #

class TestDatabaseSchema(unittest.TestCase):

    def test_new_tables_created(self):
        """Ensure all 4 scanner tables exist after SubRosaSQLiteDB init."""
        import sqlite3
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            # Simulate schema creation
            from app.db.sqlite_db import SQLITE_SCHEMA
            conn = sqlite3.connect(str(db_path))
            conn.executescript(SQLITE_SCHEMA)
            conn.commit()

            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            conn.close()

        required = {
            "prescription_scans",
            "prescription_scan_items",
            "medicine_catalog",
            "prescription_item_audits",
        }
        self.assertTrue(required.issubset(tables),
                        f"Missing tables: {required - tables}")

    def test_prescription_scans_columns(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            from app.db.sqlite_db import SQLITE_SCHEMA
            conn = sqlite3.connect(str(db_path))
            conn.executescript(SQLITE_SCHEMA)
            cols = {
                row[1]
                for row in conn.execute("PRAGMA table_info(prescription_scans)").fetchall()
            }
            conn.close()

        required_cols = {
            "id", "patient_id", "image_hash", "ocr_raw_text",
            "ocr_lines_json", "overall_confidence", "verification_status",
        }
        self.assertTrue(required_cols.issubset(cols),
                        f"Missing columns: {required_cols - cols}")


# ── 5. Catalog JSON ───────────────────────────────────────────────────────── #

class TestSyntheticCatalog(unittest.TestCase):

    def test_catalog_loads_valid_json(self):
        catalog_path = ROOT / "backend" / "app" / "data" / "synthetic_medicine_catalog.json"
        self.assertTrue(catalog_path.exists(), "Catalog file missing")
        with open(catalog_path) as f:
            data = json.load(f)
        self.assertIn("medicines", data)
        self.assertGreater(len(data["medicines"]), 0)

    def test_catalog_has_required_fields(self):
        catalog_path = ROOT / "backend" / "app" / "data" / "synthetic_medicine_catalog.json"
        with open(catalog_path) as f:
            data = json.load(f)
        for med in data["medicines"]:
            for field in ("id", "generic_name", "brand_names", "strengths", "formulations"):
                self.assertIn(field, med, f"Field '{field}' missing in {med.get('id')}")


# ── 6. API & RBAC Smoke Tests ─────────────────────────────────────────────── #

class TestPrescriptionScannerAPI(unittest.TestCase):

    def _client(self):
        from fastapi.testclient import TestClient
        from app.main import app
        return TestClient(app)

    def test_unauthenticated_requests_rejected(self):
        client = self._client()
        self.assertEqual(client.get("/api/prescriptions/scans").status_code, 401)
        self.assertEqual(client.post("/api/prescriptions/scan").status_code, 401)
        self.assertEqual(client.get("/api/prescriptions/scans/fake/image").status_code, 401)

    def test_scan_endpoint_exists(self):
        client = self._client()
        resp = client.post(
            "/api/prescriptions/scan",
            headers={"X-Demo-Role": "patient"},
        )
        self.assertNotEqual(resp.status_code, 404)

    def test_list_scans_endpoint(self):
        client = self._client()
        resp = client.get(
            "/api/prescriptions/scans",
            headers={"X-Demo-Role": "patient"},
        )
        self.assertEqual(resp.status_code, 200)

    def test_cross_patient_access_denied(self):
        client = self._client()
        resp = client.get(
            "/api/prescriptions/scans?patient_id=PT-OTHER-999",
            headers={"X-Demo-Role": "patient"},
        )
        self.assertEqual(resp.status_code, 403)

    def test_patient_cannot_verify_or_approve(self):
        client = self._client()
        r1 = client.post(
            "/api/prescriptions/scans/fake-scan/items/fake-item/verify",
            headers={"X-Demo-Role": "patient"},
            json={"notes": "self-approve attempt"},
        )
        r2 = client.post(
            "/api/prescriptions/scans/fake-scan/approve",
            headers={"X-Demo-Role": "patient"},
        )
        self.assertEqual(r1.status_code, 403)
        self.assertEqual(r2.status_code, 403)

    def test_scan_rejects_bad_mime(self):
        """Non-image content type should return 415."""
        client = self._client()
        resp = client.post(
            "/api/prescriptions/scan",
            headers={"X-Demo-Role": "patient"},
            files={"file": ("bad.exe", b"not_an_image", "application/octet-stream")},
        )
        self.assertEqual(resp.status_code, 415)

    def test_scan_rejects_oversized(self):
        """Files over 10 MB should return 413."""
        client = self._client()
        big_data = b"x" * (10 * 1024 * 1024 + 1)
        resp = client.post(
            "/api/prescriptions/scan",
            headers={"X-Demo-Role": "patient"},
            files={"file": ("big.jpg", big_data, "image/jpeg")},
        )
        self.assertEqual(resp.status_code, 413)

    def test_nonexistent_scan_returns_404(self):
        client = self._client()
        resp = client.get(
            "/api/prescriptions/scans/nonexistent-scan-id",
            headers={"X-Demo-Role": "patient"},
        )
        self.assertEqual(resp.status_code, 404)

    def test_patch_item_bad_field_rejected(self):
        """PATCH with a disallowed field name should return 400."""
        client = self._client()
        resp = client.patch(
            "/api/prescriptions/scans/fake-scan/items/fake-item",
            headers={"X-Demo-Role": "patient"},
            json={"field_name": "ocr_raw_line", "new_value": "hack"},
        )
        self.assertEqual(resp.status_code, 400)


# ── 7. Extractor & Catalog Seeding Tests ──────────────────────────────────── #

class TestExtractorAndCatalogSeed(unittest.TestCase):

    def test_extractor_constructs_chat_request_and_parses(self):
        import asyncio
        from app.ai.providers.base import ChatRequest, ChatResponse
        from app.services.prescription_scanner.extractor import extract_prescription
        from app.services.prescription_scanner.ocr_engine import OCRLine

        fake_json = json.dumps({
            "doctor_name": "Dr. Kavita Rao",
            "doctor_registration": "APMC-4921",
            "clinic_name": "SUB ROSA Clinic",
            "prescription_date": "2026-11-28",
            "medicines": [{
                "source_line_ids": [0],
                "raw_name": "Tab. Paracetamol 500 mg",
                "strength": "500 mg",
                "formulation": "Tablet",
                "route": "Oral",
                "prescribed_dose": "1 tablet",
                "frequency_raw": "BD",
                "timing": "after meals",
                "duration": "5 days",
                "special_instructions": None,
            }],
        })
        captured = {}

        def fake_chat(req):
            captured["req"] = req
            return ChatResponse(
                request_id=req.request_id,
                provider="ollama",
                model="qwen3:4b",
                content=f"<think>reasoning</think>\n```json\n{fake_json}\n```",
            )

        with patch("app.ai.provider_manager.ai_manager.chat", side_effect=fake_chat):
            res = asyncio.run(extract_prescription(
                "Tab. Paracetamol 500 mg BD x 5 days",
                [OCRLine(text="Tab. Paracetamol 500 mg BD x 5 days", confidence=0.95, line_id=0)],
            ))

        self.assertIsInstance(captured["req"], ChatRequest)
        self.assertTrue(res.extraction_ok)
        self.assertEqual(res.doctor_name, "Dr. Kavita Rao")
        self.assertEqual(len(res.medicines), 1)
        self.assertEqual(res.medicines[0].raw_name, "Tab. Paracetamol 500 mg")

    def test_extractor_handles_malformed_json(self):
        import asyncio
        from app.ai.providers.base import ChatResponse
        from app.services.prescription_scanner.extractor import extract_prescription

        def fake_chat(req):
            return ChatResponse(
                request_id=req.request_id,
                provider="ollama",
                model="qwen3:4b",
                content="NOT VALID JSON {{{",
            )

        with patch("app.ai.provider_manager.ai_manager.chat", side_effect=fake_chat):
            res = asyncio.run(extract_prescription("some ocr text", []))

        self.assertFalse(res.extraction_ok)
        self.assertIn("invalid JSON", res.error_message)
        self.assertEqual(res.llm_raw_response, "NOT VALID JSON {{{")

    def test_catalog_seeding_idempotent(self):
        import sqlite3
        from app.db.sqlite_db import SubRosaSQLiteDB
        with tempfile.TemporaryDirectory() as tmpdir:
            db = SubRosaSQLiteDB(db_path=Path(tmpdir) / "seed_test.db")
            with db.connect() as conn:
                db._seed_medicine_catalog(conn)
                count = conn.execute("SELECT COUNT(*) FROM medicine_catalog").fetchone()[0]
        self.assertEqual(count, 15)


if __name__ == "__main__":
    unittest.main()
