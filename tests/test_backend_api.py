import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.db.sqlite_db import sqlite_db  # noqa: E402


class SubRosaMasterSystemTests(unittest.TestCase):
    def setUp(self) -> None:
        sqlite_db.reset()
        self.client = TestClient(app)
        self.pt_headers = {"X-Demo-Role": "patient"}
        self.dr_headers = {"X-Demo-Role": "clinician"}
        self.cg_headers = {"X-Demo-Role": "caregiver"}
        self.adm_headers = {"X-Demo-Role": "admin"}

    def test_health_and_grok_voice_boundary(self) -> None:
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["database"], "sqlite_relational")
        self.assertEqual(data["rag_status"], "qdrant_local_ready")

        voice = self.client.post("/api/voice/session", headers=self.pt_headers)
        self.assertEqual(voice.status_code, 200)
        self.assertFalse(voice.json()["configured"])
        self.assertIn("wss://api.x.ai/v1/realtime", voice.json()["ws_url"])

    def test_lan_cors_origins_allowed(self) -> None:
        for origin in (
            "http://192.168.0.100:8123",
            "http://192.168.0.100:5173",
            "http://192.168.0.100",
            "https://192.168.0.100:8123",
            "https://192.168.0.100:5173",
            "https://192.168.0.100",
        ):
            preflight = self.client.options(
                "/api/health",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "GET",
                },
            )
            self.assertEqual(preflight.status_code, 200)
            self.assertEqual(preflight.headers.get("access-control-allow-origin"), origin)

    def test_15_step_master_patient_profile_workflow(self) -> None:
        # 1. Fetch unified profile & check completion engine
        p = self.client.get("/api/profile/full", headers=self.pt_headers)
        self.assertEqual(p.status_code, 200)
        self.assertEqual(p.json()["completion"]["percentage"], 100)
        self.assertEqual(p.json()["identity"]["verification_status"], "partially_verified")

        # 2. Update identity & contact/address
        id_res = self.client.put(
            "/api/profile/identity",
            headers=self.pt_headers,
            json={"full_name": "Aarav K. Sharma (Demo)", "age": 45, "sex_at_birth": "Male", "primary_language": "Telugu"},
        )
        self.assertEqual(id_res.status_code, 200)
        self.assertEqual(id_res.json()["identity"]["age"], 45)

        cnt_res = self.client.put(
            "/api/profile/contact",
            headers=self.pt_headers,
            json={
                "primary_phone": "+91-90000-11111",
                "email": "demo.patient@subrosa.example",
                "line1": "12 Beach Road",
                "city": "Visakhapatnam",
                "state": "Andhra Pradesh",
                "postal_code": "530002",
            },
        )
        self.assertEqual(cnt_res.status_code, 200)

        # 3. Add & edit emergency contact
        ec_res = self.client.post(
            "/api/profile/emergency-contacts",
            headers=self.pt_headers,
            json={"contact_name": "Ravi Sharma", "relationship": "Brother", "primary_phone": "+91-90000-22222", "priority_order": 2},
        )
        self.assertEqual(ec_res.status_code, 200)
        self.assertEqual(len(ec_res.json()["emergency_contacts"]), 2)

        # 4-7. Medical background, allergy, condition, medication
        self.assertEqual(
            self.client.put("/api/profile/medical-background", headers=self.pt_headers, json={"summary_notes": "Asthma + recent fatigue"}).status_code,
            200,
        )
        self.assertEqual(
            self.client.post("/api/profile/allergies", headers=self.pt_headers, json={"allergen": "Sulfa Drugs", "category": "Medication", "reaction": "Hives", "severity": "Moderate"}).status_code,
            200,
        )
        self.assertEqual(
            self.client.post("/api/profile/conditions", headers=self.pt_headers, json={"condition_name": "Vitamin D Deficiency", "clinical_status": "Active"}).status_code,
            200,
        )
        self.assertEqual(
            self.client.post("/api/profile/medications", headers=self.pt_headers, json={"medication_name": "Cholecalciferol", "dosage": "60000 IU", "frequency": "Weekly"}).status_code,
            200,
        )

        # 8-9. Upload PDF & verify Qdrant RAG indexing + search
        pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nstream\nBT (Ferritin 12 ng/mL low iron stores) Tj ET\nendstream\n%%EOF"
        up = self.client.post(
            "/api/documents/upload",
            headers=self.pt_headers,
            data={"category": "Lab Report"},
            files={"file": ("ferritin_panel.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )
        self.assertEqual(up.status_code, 200)
        doc = up.json()["document"]
        self.assertIn("Ferritin 12", doc["extracted_text"])

        rag = self.client.post("/api/rag/search", headers=self.pt_headers, json={"query": "ferritin iron stores"})
        self.assertEqual(rag.status_code, 200)
        self.assertTrue(any("Ferritin 12" in c["text"] for c in rag.json()["chunks"]))

        # 10. Add vital measurements (BMI auto-computed)
        vit = self.client.post(
            "/api/profile/vitals",
            headers=self.pt_headers,
            json={"height_cm": 175.0, "weight_kg": 70.0, "bp_systolic": 118, "bp_diastolic": 76, "pulse_bpm": 70, "device_source": "validated_device"},
        )
        self.assertEqual(vit.status_code, 200)
        self.assertAlmostEqual(vit.json()["vitals"][0]["bmi"], 22.9, places=1)

        # 11-12. Connect clinician & manage consent
        self.assertEqual(
            self.client.post("/api/profile/care-team", headers=self.pt_headers, json={"clinician_id": "CLN-DR-09", "relationship_role": "Specialist"}).status_code,
            200,
        )
        con_res = self.client.patch("/api/profile/consents/con-4", headers=self.pt_headers, json={"granted": True})
        self.assertEqual(con_res.status_code, 200)

        # 14. Export permitted profile JSON & ReportLab PDF
        exp = self.client.get("/api/profile/export", headers=self.pt_headers)
        self.assertEqual(exp.status_code, 200)
        self.assertEqual(exp.json()["profile"]["identity"]["age"], 45)

        pdf_res = self.client.get("/api/reports/summary.pdf", headers=self.pt_headers)
        self.assertEqual(pdf_res.status_code, 200)
        self.assertTrue(pdf_res.content.startswith(b"%PDF"))

    def test_rbac_clinician_caregiver_expiry_and_admin_restrictions(self) -> None:
        # Patient cannot verify clinical records
        deny_pt = self.client.post(
            "/api/profile/clinician/verify",
            headers=self.pt_headers,
            json={"table": "patient_profiles", "record_id": "PT-SR-0042", "verified": True},
        )
        self.assertEqual(deny_pt.status_code, 403)

        # Clinician can verify & request missing info
        ok_dr = self.client.post(
            "/api/profile/clinician/verify",
            headers=self.dr_headers,
            json={"table": "patient_profiles", "record_id": "PT-SR-0042", "verified": True},
        )
        self.assertEqual(ok_dr.status_code, 200)
        self.assertEqual(ok_dr.json()["identity"]["verification_status"], "clinician_verified")

        req_mi = self.client.post(
            "/api/profile/clinician/request-missing-info",
            headers=self.dr_headers,
            json={"section": "Allergies", "message": "Clarify reaction year."},
        )
        self.assertEqual(req_mi.status_code, 200)

        # Caregiver with view_summary scope can read, cannot write
        self.assertEqual(self.client.get("/api/profile/full", headers=self.cg_headers).status_code, 200)
        self.assertEqual(
            self.client.post("/api/profile/allergies", headers=self.cg_headers, json={"allergen": "Dust", "category": "Environmental", "reaction": "Sneeze", "severity": "Mild"}).status_code,
            403,
        )

        # Revoked caregiver authorization blocks even read
        with sqlite_db.connect() as conn:
            conn.execute("UPDATE caregiver_authorizations SET status='expired' WHERE id='cga-1'")
        self.assertEqual(self.client.get("/api/profile/full", headers=self.cg_headers).status_code, 403)

        # Admin gets audit-only payload, no clinical records
        adm = self.client.get("/api/profile/full", headers=self.adm_headers)
        self.assertEqual(adm.status_code, 200)
        self.assertTrue(adm.json()["admin_only"])
        self.assertNotIn("allergies", adm.json())

    def test_auth_session_revocation_memories_and_conversations(self) -> None:
        login = self.client.post(
            "/api/auth/login",
            json={"email": "demo.patient@subrosa.example", "password": "demo123"},
        )
        self.assertEqual(login.status_code, 200)
        token = login.json()["access_token"]
        bearer = {"Authorization": f"Bearer {token}"}

        # Long-term memory CRUD
        m = self.client.post("/api/memories", headers=bearer, json={"category": "preference", "memory": "Prefers Telugu voice replies"})
        self.assertEqual(m.status_code, 200)
        mem_id = m.json()["memory"]["id"]
        self.assertEqual(self.client.patch(f"/api/memories/{mem_id}", headers=bearer, json={"memory": "Prefers Telugu with English medical terms"}).status_code, 200)

        # Conversation + RAG-grounded assistant turn
        ai = self.client.post("/api/assistant/query", headers=bearer, json={"message": "Can you diagnose cancer?", "language": "en"})
        self.assertEqual(ai.status_code, 200)
        self.assertIn("cannot diagnose", ai.json()["reply"].lower())
        conv_id = ai.json()["conversation_id"]
        self.assertEqual(len(self.client.get(f"/api/conversations/{conv_id}", headers=bearer).json()["messages"]), 2)

        # Revoke session and verify token becomes invalid (401)
        prof = self.client.get("/api/profile/full", headers=bearer).json()
        latest_sid = prof["sessions"][0]["id"]
        self.assertEqual(self.client.post(f"/api/profile/sessions/{latest_sid}/revoke", headers=bearer).status_code, 200)
        self.assertEqual(self.client.get("/api/profile/full", headers=bearer).status_code, 401)

    def test_rppg_measurement_logging_regression(self) -> None:
        res = self.client.post(
            "/api/rppg/measurements",
            headers=self.pt_headers,
            json={"bpm": 76, "sqi": "Good (0.88)", "mode": "Webcam ROI", "referenceBpm": 75},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["measurement"]["bpm"], 76)
        ws = self.client.get("/api/workspace", headers=self.pt_headers).json()
        matched = [m for m in ws["rppgMeasurements"] if m["bpm"] == 76]
        self.assertTrue(matched)
        self.assertEqual(matched[0]["referenceBpm"], 75)
        self.assertEqual(matched[0]["mode"], "Webcam ROI")


if __name__ == "__main__":
    unittest.main()
