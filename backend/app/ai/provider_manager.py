"""
Centralized AI Provider Manager (Phase 1+).

All LLM and embedding requests in ADITYA pass through `ai_manager`.
Tracks active requests for cooperative cancellation and exposes localhost health diagnostics
without leaking secrets or Ollama admin endpoints.

Provider selection (in priority order):
  1. Groq   — only if cloud_ai_enabled=True AND groq_enabled=True AND GROQ_API_KEY is set
  2. Ollama — local qwen3:4b (private, offline-capable, default)
  3. Offline fallback — handled by assistant_adapter for graceful degradation

Embeddings always use Ollama (Groq has no embeddings endpoint).
"""

from __future__ import annotations

import logging
import threading
from typing import Any, Dict, Iterator, List, Optional

from app.ai.providers.base import (
    AIProvider,
    CancellationToken,
    ChatChunk,
    ChatRequest,
    ChatResponse,
    GenerationCancelledError,
)
from app.ai.providers.cloud_provider_disabled import DisabledCloudProvider
from app.ai.providers.groq_provider import GroqProvider
from app.ai.providers.ollama_provider import OllamaProvider

logger = logging.getLogger("subrosa.ai.manager")


def _build_primary_provider() -> AIProvider:
    """Auto-select the best available provider based on explicit opt-in configuration."""
    try:
        from app.config import settings
        if (
            getattr(settings, "cloud_ai_enabled", False)
            and getattr(settings, "groq_enabled", False)
            and getattr(settings, "groq_api_key", "")
        ):
            logger.info("Primary AI provider: Groq (%s)", settings.groq_model)
            return GroqProvider()
    except Exception as exc:
        logger.warning("Could not initialise Groq provider: %s — falling back to Ollama", exc)
    logger.info("Primary AI provider: Ollama (local)")
    return OllamaProvider()


class AIProviderManager:
    def __init__(self, primary: Optional[AIProvider] = None) -> None:
        self._primary: AIProvider = primary or _build_primary_provider()
        self._ollama: OllamaProvider = OllamaProvider()  # always used for embeddings
        self._cloud_guard = DisabledCloudProvider()
        self._lock = threading.Lock()
        self._active_tokens: Dict[str, CancellationToken] = {}
        self._last_error: Optional[str] = None
        self._last_telemetry: Dict[str, Any] = {}

    def set_primary_provider(self, provider: AIProvider) -> None:
        """Allow explicit dependency injection for unit tests."""
        with self._lock:
            self._primary = provider

    def register_request(self, request: ChatRequest) -> CancellationToken:
        token = request.cancel_token or CancellationToken()
        request.cancel_token = token
        with self._lock:
            self._active_tokens[request.request_id] = token
        return token

    def unregister_request(self, request_id: str) -> None:
        with self._lock:
            self._active_tokens.pop(request_id, None)

    def cancel_request(self, request_id: str) -> bool:
        with self._lock:
            token = self._active_tokens.get(request_id)
        if not token:
            return False
        token.cancel()
        logger.info("Cancelled AI request id=%s", request_id)
        return True

    def list_active_requests(self) -> List[str]:
        with self._lock:
            return list(self._active_tokens.keys())

    def chat(self, request: ChatRequest) -> ChatResponse:
        self.register_request(request)
        try:
            resp = self._primary.chat(request)
            self._last_error = None
            self._last_telemetry = resp.telemetry
            logger.info(
                "AI chat ok req=%s model=%s tokens=%s ms=%s",
                resp.request_id,
                resp.model,
                resp.telemetry.get("eval_count"),
                resp.telemetry.get("total_duration_ms"),
            )
            return resp
        except GenerationCancelledError as exc:
            self._last_error = exc.user_message
            raise
        except Exception as exc:
            self._last_error = getattr(exc, "user_message", str(exc))
            logger.warning("AI chat error req=%s err=%s", request.request_id, self._last_error)
            raise
        finally:
            self.unregister_request(request.request_id)

    def stream_chat(self, request: ChatRequest) -> Iterator[ChatChunk]:
        self.register_request(request)
        try:
            for chunk in self._primary.stream_chat(request):
                if chunk.done and chunk.telemetry:
                    self._last_error = None
                    self._last_telemetry = chunk.telemetry
                    logger.info(
                        "AI stream ok req=%s model=%s tokens=%s ms=%s",
                        request.request_id,
                        chunk.model,
                        chunk.telemetry.get("eval_count"),
                        chunk.telemetry.get("total_duration_ms"),
                    )
                yield chunk
        except GenerationCancelledError as exc:
            self._last_error = exc.user_message
            raise
        except Exception as exc:
            self._last_error = getattr(exc, "user_message", str(exc))
            logger.warning("AI stream error req=%s err=%s", request.request_id, self._last_error)
            raise
        finally:
            self.unregister_request(request.request_id)

    def embed(self, texts: List[str], model: Optional[str] = None) -> List[List[float]]:
        # Embeddings always use local Ollama regardless of primary provider
        # (Groq has no embeddings endpoint; local embeddings stay private).
        return self._ollama.embed(texts, model=model)

    def health_status(self) -> Dict[str, Any]:
        primary_status = self._primary.health_check()
        cloud_status = self._cloud_guard.health_check()
        try:
            from app.config import settings
            if getattr(settings, "cloud_ai_enabled", False) and isinstance(self._primary, GroqProvider):
                cloud_status = {
                    "provider": self._primary.name,
                    "status": primary_status.get("status", "unknown"),
                    "reachable": bool(primary_status.get("reachable")),
                    "model": primary_status.get("model"),
                }
        except Exception:
            pass

        health: Dict[str, Any] = {
            **primary_status,
            "cloud_provider": cloud_status,
            "active_requests": len(self.list_active_requests()),
            "last_telemetry": self._last_telemetry,
            "last_error": self._last_error,
        }
        # Preserve Ollama embedding visibility even when Groq is primary.
        if not isinstance(self._primary, OllamaProvider):
            ollama_health = self._ollama.health_check()
            health["ollama_embeddings"] = ollama_health
            health["embed_model_available"] = bool(ollama_health.get("embed_model_available", False))
        return health


ai_manager = AIProviderManager()
