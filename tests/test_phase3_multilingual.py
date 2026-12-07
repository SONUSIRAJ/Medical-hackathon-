import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.ai.intelligence import check_multilingual_emergency, detect_language  # noqa: E402
from app.db.sqlite_db import sqlite_db  # noqa: E402
from app.main import app  # noqa: E402


DATASET_PATH = ROOT / "tests" / "data" / "multilingual_eval_dataset.json"


class Phase3MultilingualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))

    def setUp(self) -> None:
        sqlite_db.reset()
        self.client = TestClient(app)
        self.pt_headers = {"X-Demo-Role": "patient"}

    def test_multilingual_detection_dataset(self) -> None:
        for case in self.dataset["language_cases"]:
            res = detect_language(case["text"])
            self.assertEqual(res.response_language, case["expected_reply_lang"], msg=f"Failed {case['id']}: {res}")
            if "expected_code" in case:
                self.assertEqual(res.detected_code, case["expected_code"], msg=f"Failed code {case['id']}: {res}")
            if "expected_switch" in case:
                self.assertEqual(res.explicit_switch, case["expected_switch"], msg=f"Failed switch {case['id']}")

    def test_conversation_continuity_for_short_followups(self) -> None:
        history = [{"role": "user", "language": "te", "content": "నాకు తలనొప్పిగా ఉంది."}]
        short = detect_language("11.4?", preferred_language="en", history=history)
        self.assertEqual(short.response_language, "te")

        history_hi = [{"role": "user", "language": "hi", "content": "Hindi mein batao"}]
        short_hi = detect_language("aur?", preferred_language="en", history=history_hi)
        self.assertEqual(short_hi.response_language, "hi")

    def test_multilingual_emergency_and_negation_dataset(self) -> None:
        for case in self.dataset["emergency_cases"]:
            emg = check_multilingual_emergency(case["text"], response_language=case["lang"])
            self.assertEqual(emg.triggered, case["expect_emergency"], msg=f"Failed emergency {case['id']}: {emg}")
            if case["expect_emergency"]:
                self.assertTrue(len(emg.reply) > 20)
                for cat in case.get("categories", []):
                    self.assertIn(cat, emg.matched_categories, msg=f"Missing category {cat} in {case['id']}")

        # Negated chest pain through full API must NOT trigger emergency guard
        neg_res = self.client.post(
            "/api/assistant/query",
            headers=self.pt_headers,
            json={"message": "Naaku chest pain ledu, just mild fatigue.", "language": "en"},
        )
        self.assertEqual(neg_res.status_code, 200)
        self.assertFalse(neg_res.json().get("emergency_triggered"))

        # Active Telugu emergency through full API triggers immediate Telugu emergency guard
        pos_res = self.client.post(
            "/api/assistant/query",
            headers=self.pt_headers,
            json={"message": "నాకు ఛాతీ నొప్పి మరియు ఊపిరి ఆడటం లేదు.", "language": "en"},
        )
        self.assertEqual(pos_res.status_code, 200)
        self.assertTrue(pos_res.json().get("emergency_triggered"))
        self.assertEqual(pos_res.json()["language"], "te")
        self.assertEqual(pos_res.json()["provider"], "subrosa-emergency-guard")

    def test_live_qwen3_multilingual_responses_and_term_preservation(self) -> None:
        from app.config import settings as _s
        VALID_PROVIDERS = {f"ollama:{_s.ollama_model}"}
        groq_ok = bool(
            getattr(_s, "cloud_ai_enabled", False)
            and getattr(_s, "groq_enabled", False)
            and getattr(_s, "groq_api_key", "")
        )
        if groq_ok:
            VALID_PROVIDERS.add(f"groq:{_s.groq_model}")

        status = self.client.get("/api/ai/status", headers=self.pt_headers).json()
        # Only skip if BOTH Ollama and Groq are unavailable
        ollama_ok = status.get("reachable") and status.get("model_available")
        if not ollama_ok and not groq_ok:
            self.skipTest("No AI provider available (Ollama not running and Groq not enabled).")

        # 1. English numeric & unit preservation
        en_res = self.client.post(
            "/api/assistant/query",
            headers=self.pt_headers,
            json={"message": "My lab report says Hemoglobin 11.4 g/dL. Repeat that exact number and unit and explain briefly.", "language": "en"},
        )
        self.assertEqual(en_res.status_code, 200)
        en_data = en_res.json()
        self.assertIn(en_data["provider"], VALID_PROVIDERS, msg=f"Unexpected provider: {en_data['provider']}")
        self.assertIn("11.4", en_data["reply"])

        # 2. Telugu script response
        te_res = self.client.post(
            "/api/assistant/query",
            headers=self.pt_headers,
            json={"message": "నాకు తలనొప్పిగా ఉంది. డాక్టర్‌ను ఎప్పుడు కలవాలి?", "language": "en"},
        )
        self.assertEqual(te_res.status_code, 200)
        te_data = te_res.json()
        self.assertEqual(te_data["language"], "te")
        self.assertIn(te_data["provider"], VALID_PROVIDERS, msg=f"Unexpected provider: {te_data['provider']}")
        self.assertTrue(any("\u0c00" <= ch <= "\u0c7f" for ch in te_data["reply"]), msg=f"Expected Telugu script in: {te_data['reply']}")

        # 3. Hindi script response
        hi_res = self.client.post(
            "/api/assistant/query",
            headers=self.pt_headers,
            json={"message": "मुझे सिर दर्द हो रहा है। डॉक्टर को कब दिखाना चाहिए?", "language": "en"},
        )
        self.assertEqual(hi_res.status_code, 200)
        hi_data = hi_res.json()
        self.assertEqual(hi_data["language"], "hi")
        self.assertIn(hi_data["provider"], VALID_PROVIDERS, msg=f"Unexpected provider: {hi_data['provider']}")
        self.assertTrue(any("\u0900" <= ch <= "\u097f" for ch in hi_data["reply"]), msg=f"Expected Hindi script in: {hi_data['reply']}")

        # 4. Mixed Telugu-English with number preservation + conversation language continuity
        mix_res = self.client.post(
            "/api/assistant/query",
            headers=self.pt_headers,
            json={"message": "Naaku headache ga undhi. Hb 11.4 g/dL gurinchi simple ga cheppandi.", "language": "en"},
        )
        self.assertEqual(mix_res.status_code, 200)
        mix_data = mix_res.json()
        self.assertEqual(mix_data["language"], "te")
        self.assertIn("11.4", mix_data["reply"])
        conv_id = mix_data["conversation_id"]

        # Short follow-up in same conversation preserves Telugu continuity
        cont_res = self.client.post(
            "/api/assistant/query",
            headers=self.pt_headers,
            json={"message": "Ok, next?", "language": "en", "conversation_id": conv_id},
        )
        self.assertEqual(cont_res.status_code, 200)
        self.assertEqual(cont_res.json()["language"], "te")


if __name__ == "__main__":
    unittest.main()
