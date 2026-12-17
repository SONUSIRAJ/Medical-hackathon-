"""
Centralized AI Provider & Intelligence Package for ADITYA / SUB ROSA.

All model requests flow through `ai_manager` in `provider_manager.py`.
"""

from app.ai.provider_manager import AIProviderManager, ai_manager
from app.ai.providers.base import (
    AIProviderError,
    ChatChunk,
    ChatMessage,
    ChatRequest,
    ChatResponse,
    GenerationCancelledError,
    GenerationTimeoutError,
    MalformedResponseError,
    ModelUnavailableError,
    ProviderUnavailableError,
    strip_thinking,
)

__all__ = [
    "AIProviderError",
    "AIProviderManager",
    "ChatChunk",
    "ChatMessage",
    "ChatRequest",
    "ChatResponse",
    "GenerationCancelledError",
    "GenerationTimeoutError",
    "MalformedResponseError",
    "ModelUnavailableError",
    "ProviderUnavailableError",
    "ai_manager",
    "strip_thinking",
]
