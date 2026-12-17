"""
Disabled-by-Default Cloud Provider Adapter.

Guarantees zero accidental spend on OpenAI, Grok, Gemini, or other paid cloud APIs.
Never switches silently when local Ollama is offline.
"""

from __future__ import annotations

from typing import Any, Dict, Iterator, List, Optional

from app.ai.providers.base import ChatChunk, ChatRequest, ChatResponse, ProviderUnavailableError
from app.config import settings


class DisabledCloudProvider:
    name = "cloud-disabled"

    def health_check(self) -> Dict[str, Any]:
        return {
            "provider": self.name,
            "enabled": bool(settings.cloud_ai_enabled),
            "status": "disabled_by_policy" if not settings.cloud_ai_enabled else "configured_external",
            "paid_apis_blocked": not bool(settings.cloud_ai_enabled),
        }

    def chat(self, request: ChatRequest) -> ChatResponse:
        raise ProviderUnavailableError(
            "External cloud AI providers are disabled by policy (local-first zero-spend mode).",
            detail="CLOUD_AI_ENABLED is false.",
        )

    def stream_chat(self, request: ChatRequest) -> Iterator[ChatChunk]:
        raise ProviderUnavailableError(
            "External cloud AI providers are disabled by policy (local-first zero-spend mode).",
            detail="CLOUD_AI_ENABLED is false.",
        )
        yield  # pragma: no cover

    def embed(self, texts: List[str], model: Optional[str] = None) -> List[List[float]]:
        raise ProviderUnavailableError(
            "External cloud embeddings are disabled by policy.",
            detail="CLOUD_AI_ENABLED is false.",
        )
