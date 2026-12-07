import sys
import unittest
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.ai import (  # noqa: E402
    ChatChunk,
    ChatRequest,
    ChatResponse,
    GenerationCancelledError,
    GenerationTimeoutError,
    ProviderUnavailableError,
    ai_manager,
    strip_thinking,
)
from app.ai.providers.base import CancellationToken, ThinkingStreamFilter  # noqa: E402
from app.ai.providers.cloud_provider_disabled import DisabledCloudProvider  # noqa: E402
from app.ai.providers.ollama_provider import _validate_local_base_url  # noqa: E402
from app.db.sqlite_db import sqlite_db  # noqa: E402
from app.main import app  # noqa: E402


class _MockSuccessProvider:
    name = "mock-ollama"

    def __init__(self) -> None:
        self.seen_requests: List[ChatRequest] = []

    def health_check(self) -> Dict[str, Any]:
        return {"provider": self.name, "status": "ready", "reachable": True, "model": "qwen3:4b", "model_available": True}

    def chat(self, request: ChatRequest) -> ChatResponse:
        self.seen_requests.append(request)
        return ChatResponse(
            request_id=request.request_id,
            provider="ollama:qwen3:4b",
            model="qwen3:4b",
            content=strip_thinking("<think>hidden internal reasoning</think>\n\nYour Hemoglobin was recorded as 11.4 g/dL."),
            telemetry={"eval_count": 14, "total_duration_ms": 120.0},
        )

    def stream_chat(self, request: ChatRequest) -> Iterator[ChatChunk]:
        self.seen_requests.append(request)
        filt = ThinkingStreamFilter()
        for piece in ["<think>secret ", "reasoning</think>", "Hello ", "from ADITYA!"]:
            out = filt.feed(piece)
            if out:
                yield ChatChunk(request_id=request.request_id, delta=out, done=False, model="qwen3:4b")
        tail = filt.flush()
        yield ChatChunk(request_id=request.request_id, delta=tail, done=True, model="qwen3:4b", telemetry={"eval_count": 5})

    def embed(self, texts: List[str], model: Optional[str] = None) -> List[List[float]]:
        return [[0.0] * 768 for _ in texts]


class _MockFailingProvider:
    name = "mock-down"

    def __init__(self, exc: Exception) -> None:
        self.exc = exc

    def health_check(self) -> Dict[str, Any]:
        return {"provider": self.name, "status": "unavailable", "reachable": False}

    def chat(self, request: ChatRequest) -> ChatResponse:
        raise self.exc

    def stream_chat(self, request: ChatRequest) -> Iterator[ChatChunk]:
        raise self.exc
        yield  # pragma: no cover

    def embed(self, texts: List[str], model: Optional[str] = None) -> List[List[float]]:
        raise self.exc


class Phase1LocalAIProviderTests(unittest.TestCase):
    def setUp(self) -> None:
        sqlite_db.reset()
        self.client = TestClient(app)
        self.pt_headers = {"X-Demo-Role": "patient"}
        self._orig_provider = ai_manager._primary

    def tearDown(self) -> None:
        ai_manager.set_primary_provider(self._orig_provider)

    def test_think_stripping_batch_and_stream(self) -> None:
        self.assertEqual(strip_thinking("<think>abc\n123</think>\nFinal answer"), "Final answer")
        self.assertEqual(strip_thinking("untagged reasoning\n</think>\n\nOK"), "OK")
        self.assertEqual(strip_thinking("Hello <think>truncated"), "Hello")

        f = ThinkingStreamFilter()
        parts = [f.feed(p) for p in ["<thi", "nk>hid", "den</thi", "nk>Visible ", "Reply"]]
        parts.append(f.flush())
        self.assertEqual("".join(parts), "Visible Reply")

    def test_localhost_guard_and_disabled_cloud_policy(self) -> None:
        self.assertEqual(_validate_local_base_url("http://127.0.0.1:11434/"), "http://127.0.0.1:11434")
        with self.assertRaises(ProviderUnavailableError):
            _validate_local_base_url("https://api.openai.com/v1")

        cloud = DisabledCloudProvider()
        self.assertEqual(cloud.health_check()["status"], "disabled_by_policy")
        with self.assertRaises(ProviderUnavailableError):
            cloud.chat(ChatRequest(messages=[]))

    def test_mocked_chat_history_streaming_cancellation_and_errors(self) -> None:
        mock = _MockSuccessProvider()
        ai_manager.set_primary_provider(mock)

        # Turn 1 creates conversation and passes through AIProviderManager
        r1 = self.client.post("/api/assistant/query", headers=self.pt_headers, json={"message": "Explain my records", "language": "en"})
        self.assertEqual(r1.status_code, 200)
        d1 = r1.json()
        self.assertFalse(d1["fallback_used"])
        self.assertEqual(d1["provider"], "ollama:qwen3:4b")
        self.assertNotIn("<think>", d1["reply"])
        conv_id = d1["conversation_id"]

        # Turn 2 passes prior conversation history
        r2 = self.client.post(
            "/api/assistant/query",
            headers=self.pt_headers,
            json={"message": "What else?", "language": "en", "conversation_id": conv_id},
        )
        self.assertEqual(r2.status_code, 200)
        self.assertGreaterEqual(len(mock.seen_requests[-1].messages), 3)

        # Streaming SSE endpoint filters <think> and persists turn
        stream_res = self.client.post(
            "/api/assistant/stream",
            headers=self.pt_headers,
            json={"message": "Say hi", "language": "en", "conversation_id": conv_id},
        )
        self.assertEqual(stream_res.status_code, 200)
        body = stream_res.text
        self.assertIn("Hello ", body)
        self.assertIn("from ADITYA!", body)
        self.assertNotIn("secret", body)

        # Active cancellation token registration & cancel endpoint
        tok = CancellationToken()
        req = ChatRequest(messages=[], cancel_token=tok, request_id="req-cancel-test")
        ai_manager.register_request(req)
        try:
            c_res = self.client.post("/api/ai/cancel/req-cancel-test", headers=self.pt_headers)
            self.assertEqual(c_res.status_code, 200)
            self.assertTrue(c_res.json()["cancelled"])
            self.assertTrue(tok.is_cancelled)
        finally:
            ai_manager.unregister_request("req-cancel-test")

        # Server unavailable & timeout never crash the app; safe fallback engages
        for exc in (
            ProviderUnavailableError("Ollama offline"),
            GenerationTimeoutError("Ollama timed out"),
            GenerationCancelledError("Cancelled"),
        ):
            ai_manager.set_primary_provider(_MockFailingProvider(exc))
            fb = self.client.post("/api/assistant/query", headers=self.pt_headers, json={"message": "Hello", "language": "en"})
            self.assertEqual(fb.status_code, 200)
            self.assertTrue(fb.json()["fallback_used"])
            self.assertEqual(fb.json()["provider"], "subrosa-offline-fallback")

    def test_live_ollama_qwen3_health_and_chat_through_api(self) -> None:
        health = self.client.get("/api/health").json()
        self.assertIn("local_ai", health)
        ai_status = self.client.get("/api/ai/status", headers=self.pt_headers)
        self.assertEqual(ai_status.status_code, 200)
        status_json = ai_status.json()
        if not status_json.get("reachable") or not status_json.get("model_available"):
            self.skipTest("Local Ollama qwen3:4b not running during test.")

        self.assertTrue(status_json["embed_model_available"])
        self.assertEqual(status_json["cloud_provider"]["status"], "disabled_by_policy")

        res = self.client.post(
            "/api/assistant/query",
            headers=self.pt_headers,
            json={"message": "In one short sentence, what does Hb 11.4 g/dL mean on my uploaded CBC note?", "language": "en"},
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["provider"], "ollama:qwen3:4b")
        self.assertFalse(data["fallback_used"])
        self.assertNotIn("<think>", data["reply"])
        self.assertNotIn("</think>", data["reply"])
        self.assertTrue(len(data["reply"]) > 5)
        self.assertIn("eval_count", data.get("telemetry", {}))

    def test_groq_provider_health_cancellation_retries_and_gating(self) -> None:
        from unittest.mock import MagicMock, patch
        import httpx
        from app.ai.provider_manager import AIProviderManager, _build_primary_provider
        from app.ai.providers.base import (
            AIProviderError,
            ChatMessage,
            ChatRequest,
            GenerationCancelledError,
            ModelUnavailableError,
            ProviderUnavailableError,
        )
        from app.ai.providers.groq_provider import GroqProvider
        from app.ai.providers.ollama_provider import OllamaProvider
        from app.config import settings

        # 1. cloud_ai_enabled=False must block Groq selection even if groq_enabled and key are set
        with patch.object(settings, "cloud_ai_enabled", False), \
             patch.object(settings, "groq_enabled", True), \
             patch.object(settings, "groq_api_key", "gsk_synthetic_test_only"):
            self.assertIsInstance(_build_primary_provider(), OllamaProvider)

        # 2. Unconfigured Groq health_check reports all required fields safely
        unconf = GroqProvider(api_key="", model="openai/gpt-oss-20b")
        h_unconf = unconf.health_check()
        self.assertEqual(h_unconf["status"], "unconfigured")
        self.assertFalse(h_unconf["reachable"])
        self.assertFalse(h_unconf["model_available"])
        self.assertFalse(h_unconf["embed_model_available"])

        # 3. Reachable Groq distinguishes ready vs model_missing
        groq = GroqProvider(api_key="gsk_synthetic_test_only", model="openai/gpt-oss-20b", timeout=10.0, max_retries=2)
        with patch("app.ai.providers.groq_provider.httpx.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client_cls.return_value.__enter__.return_value = mock_client
            mock_resp = MagicMock()
            mock_resp.raise_for_status.return_value = None
            mock_resp.json.return_value = {"data": [{"id": "openai/gpt-oss-120b"}]}
            mock_client.get.return_value = mock_resp

            h_missing = groq.health_check()
            self.assertTrue(h_missing["reachable"])
            self.assertFalse(h_missing["model_available"])
            self.assertEqual(h_missing["status"], "model_missing")

            mock_resp.json.return_value = {"data": [{"id": "openai/gpt-oss-20b"}]}
            h_ready = groq.health_check()
            self.assertTrue(h_ready["reachable"])
            self.assertTrue(h_ready["model_available"])
            self.assertEqual(h_ready["status"], "ready")

        # 4. Non-retryable HTTP statuses (503, 400, 401, 404) do not retry
        for code, exc_cls in (
            (503, ProviderUnavailableError),
            (400, AIProviderError),
            (401, ProviderUnavailableError),
            (404, ModelUnavailableError),
        ):
            with patch("app.ai.providers.groq_provider.httpx.Client") as mock_client_cls:
                mock_client = MagicMock()
                mock_client_cls.return_value.__enter__.return_value = mock_client
                mock_resp = MagicMock(status_code=code, text=f"err {code}", headers={})
                mock_client.post.return_value = mock_resp
                req = ChatRequest(messages=[ChatMessage(role="user", content="Hi")])
                with self.assertRaises(exc_cls):
                    groq.chat(req)
                self.assertEqual(mock_client.post.call_count, 1, msg=f"HTTP {code} must not retry")

        # 5. HTTP 429 respects Retry-After and succeeds on retry
        with patch("app.ai.providers.groq_provider.httpx.Client") as mock_client_cls, \
             patch("app.ai.providers.groq_provider.time.sleep") as mock_sleep:
            mock_client = MagicMock()
            mock_client_cls.return_value.__enter__.return_value = mock_client
            resp_429 = MagicMock(status_code=429, text="rate limit", headers={"Retry-After": "0.2"})
            resp_200 = MagicMock(status_code=200, headers={})
            resp_200.json.return_value = {
                "model": "openai/gpt-oss-20b",
                "choices": [{"message": {"content": "Hello from synthetic Groq."}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 6, "total_tokens": 11},
            }
            mock_client.post.side_effect = [resp_429, resp_200]
            res_ok = groq.chat(ChatRequest(messages=[ChatMessage(role="user", content="Hi")]))
            self.assertEqual(res_ok.provider, "groq:openai/gpt-oss-20b")
            self.assertEqual(mock_client.post.call_count, 2)
            self.assertTrue(mock_sleep.called)

        # 6. Pre-cancelled token aborts before HTTP call
        tok = CancellationToken()
        tok.cancel()
        with self.assertRaises(GenerationCancelledError):
            groq.chat(ChatRequest(messages=[ChatMessage(role="user", content="Hi")], cancel_token=tok))
        with self.assertRaises(GenerationCancelledError):
            list(groq.stream_chat(ChatRequest(messages=[ChatMessage(role="user", content="Hi")], cancel_token=tok)))

        # 7. Manager preserves Ollama embeddings even when Groq is primary
        mgr = AIProviderManager(primary=groq)
        mgr._ollama = MagicMock()
        mgr._ollama.embed.return_value = [[0.1, 0.2]]
        self.assertEqual(mgr.embed(["synthetic text"]), [[0.1, 0.2]])
        mgr._ollama.embed.assert_called_once()


if __name__ == "__main__":
    unittest.main()
