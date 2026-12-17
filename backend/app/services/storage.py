import copy
import json
import re
from pathlib import Path
from typing import Optional

from app.services.security import hash_password

ROOT_DIR = Path(__file__).resolve().parents[3]
RUNTIME_DIR = ROOT_DIR / "backend" / "runtime_data"
UPLOAD_DIR = RUNTIME_DIR / "uploads"
STATE_FILE = RUNTIME_DIR / "workspace_state.json"


def default_case_state() -> dict:
    return {
        "patient": {
            "id": "DEMO-PT-042",
            "fullName": "Aarav Sharma (Demo)",
            "age": 44,
            "sex": "Male",
            "bloodGroup": "O+",
            "phone": "+91-90000-00042",
            "email": "demo.patient@subrosa.example",
            "preferredLanguage": "English",
            "emergencyContact": "Meera Sharma (Demo) — +91-90000-00043",
            "allergies": "Penicillin (mild rash)",
            "chronicConditions": "Mild seasonal asthma, borderline elevated fasting glucose",
            "lastUpdated": "2026-11-24",
        },
        "documents": [
            {
                "id": "doc-1",
                "name": "CBC_Lipid_Panel_Nov2026_DEMO.pdf",
                "category": "Lab Report",
                "sizeBytes": 428100,
                "uploadedAt": "2026-11-21",
                "status": "processed",
                "provenance": "extracted",
                "ocr_engine": "demo-seed",
                "extracted_text": "Hemoglobin: 11.4 g/dL | Fasting Glucose: 108 mg/dL | Total Cholesterol: 212 mg/dL",
                "summary": "Hb 11.4 g/dL (below lab reference range); Total Cholesterol 212 mg/dL; Fasting Glucose 108 mg/dL.",
                "missingNote": "Prior baseline CBC (>6 months ago) not attached for comparison.",
                "extractedFields": [
                    {"key": "Hemoglobin", "value": "11.4 g/dL", "flag": "Attention"},
                    {"key": "Fasting Glucose", "value": "108 mg/dL", "flag": "Borderline"},
                    {"key": "Total Cholesterol", "value": "212 mg/dL", "flag": "Borderline"},
                ],
                "storedPath": None,
            }
        ],
        "symptomsAndHistory": [
            {
                "id": "sym-1",
                "date": "2026-11-22",
                "title": "Persistent fatigue & mild exertional breathlessness",
                "duration": "3 weeks",
                "severity": "Moderate",
                "notes": "Noticed while climbing two flights of stairs; improves with rest.",
                "provenance": "patient_provided",
            }
        ],
        "prescriptions": [
            {
                "id": "rx-1",
                "medication": "Ferrous Ascorbate + Folic Acid",
                "dosage": "100 mg / 1.5 mg (1 tablet)",
                "frequency": "Once daily",
                "duration": "30 days",
                "schedule": {"morning": False, "afternoon": True, "night": False, "prn": False},
                "instruction": "Take once daily after lunch with water. Avoid tea/coffee within 1 hour.",
                "provenance": "extracted",
                "verified": False,
            },
            {
                "id": "rx-2",
                "medication": "Salbutamol HFA Inhaler",
                "dosage": "100 mcg (1–2 puffs)",
                "frequency": "PRN",
                "duration": "Ongoing",
                "schedule": {"morning": False, "afternoon": False, "night": False, "prn": True},
                "instruction": "As needed for wheeze or chest tightness; rinse mouth if advised.",
                "provenance": "clinician_confirmed",
                "verified": True,
            },
        ],
        "riskObservations": [
            {
                "id": "obs-1",
                "title": "Combined Fatigue + Low Hemoglobin Pattern Requiring Clinical Evaluation",
                "severity": "review_priority",
                "provenance": "evidence_supported",
                "status": "pending",
                "clinicianNote": "",
                "summary": "Self-reported 3-week fatigue aligns with extracted Hb 11.4 g/dL on the November lab sheet.",
                "uncertainty": "No prior baseline ferritin, MCV, or reticulocyte panel is uploaded.",
                "referenceTitle": "Demo Reference: Primary Care Anemia Evaluation Guidance",
                "referenceExcerpt": "Clinical evaluation typically considers CBC indices (MCV), iron studies (ferritin), and medication review.",
                "sourceDocId": "doc-1",
            }
        ],
        "suggestedFollowUps": [
            {
                "id": "fu-1",
                "type": "Clinic Question",
                "text": "Confirm whether serum ferritin, vitamin B12, and MCV indices should be ordered.",
                "provenance": "ai_suggested",
                "approvedByClinician": False,
            }
        ],
        "rppgMeasurements": [
            {
                "id": "hr-1",
                "timestamp": "2026-11-24 08:30",
                "bpm": 72,
                "sqi": "Good (0.89)",
                "mode": "Demo Log",
                "referenceBpm": 72,
            }
        ],
        "reviewHistory": [],
        "auditLogs": [],
        "users": {
            "demo.patient@subrosa.example": {
                "id": "DEMO-PT-042",
                "full_name": "Aarav Sharma (Demo)",
                "email": "demo.patient@subrosa.example",
                "role": "patient",
                "password_hash": hash_password("demo123"),
            },
            "dr.rao@subrosa.example": {
                "id": "DEMO-DR-09",
                "full_name": "Dr. Kavita Rao (Demo)",
                "email": "dr.rao@subrosa.example",
                "role": "clinician",
                "password_hash": hash_password("demo123"),
            },
        },
    }


class LocalWorkspaceStorage:
    def __init__(self, persist_to_disk: bool = True) -> None:
        self.persist_to_disk = persist_to_disk
        self._state = default_case_state()
        if persist_to_disk:
            RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
            UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
            if STATE_FILE.exists():
                try:
                    self._state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
                except Exception:
                    self._state = default_case_state()

    def _save(self) -> None:
        if self.persist_to_disk:
            STATE_FILE.write_text(json.dumps(self._state, indent=2), encoding="utf-8")

    def get_state(self) -> dict:
        return self._state

    def reset(self) -> dict:
        self._state = copy.deepcopy(default_case_state())
        self._save()
        return self._state

    def save_uploaded_file(self, doc_id: str, filename: str, data: bytes) -> Optional[str]:
        if not self.persist_to_disk:
            return None
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)[:100]
        dest = UPLOAD_DIR / f"{doc_id}_{safe_name}"
        dest.write_bytes(data)
        return str(dest)

    def read_uploaded_file(self, stored_path: Optional[str]) -> Optional[bytes]:
        if not stored_path:
            return None
        p = Path(stored_path)
        if p.exists() and p.is_file():
            return p.read_bytes()
        return None

    def delete_uploaded_file(self, stored_path: Optional[str]) -> None:
        if not stored_path:
            return
        p = Path(stored_path)
        if p.exists() and p.is_file():
            p.unlink()

    def commit(self) -> None:
        self._save()


workspace_storage = LocalWorkspaceStorage(persist_to_disk=True)
