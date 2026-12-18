"""
Shared AI Provider abstractions, request/response contracts, cancellation tokens,
and Qwen thinking-output sanitization helpers.
"""

from __future__ import annotations

import re
import threading
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Protocol


class AIProviderError(Exception):
    """Base error raised by AI providers with a safe user-facing message."""

    status_code: int = 502
    code: str = "ai_provider_error"

    def __init__(self, user_message: str, detail: str = "") -> None:
        super().__init__(detail or user_message)
        self.user_message = user_message
        self.detail = detail or user_message


class ProviderUnavailableError(AIProviderError):
    status_code = 503
    code = "provider_unavailable"


class ModelUnavailableError(AIProviderError):
    status_code = 503
    code = "model_unavailable"


class GenerationTimeoutError(AIProviderError):
    status_code = 504
    code = "generation_timeout"


class GenerationCancelledError(AIProviderError):
    status_code = 499
    code = "generation_cancelled"


class MalformedResponseError(AIProviderError):
    status_code = 502
    code = "malformed_response"


class CancellationToken:
    """Thread-safe cooperative cancellation token with optional close callback."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._callbacks: List[Any] = []

    def cancel(self) -> None:
        self._event.set()
        with self._lock:
            callbacks = list(self._callbacks)
            self._callbacks.clear()
        for cb in callbacks:
            try:
                cb()
            except Exception:
                pass

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()

    def register_callback(self, cb: Any) -> None:
        with self._lock:
            if self._event.is_set():
                try:
                    cb()
                except Exception:
                    pass
                return
            self._callbacks.append(cb)


@dataclass(frozen=True)
class ChatMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class ChatRequest:
    messages: List[ChatMessage]
    system_prompt: str = ""
    model: Optional[str] = None
    temperature: float = 0.4
    max_tokens: int = 512
    context_length: Optional[int] = None
    disable_thinking: Optional[bool] = None
    request_id: str = field(default_factory=lambda: f"req-{uuid.uuid4().hex[:12]}")
    timeout_seconds: Optional[float] = None
    cancel_token: Optional[CancellationToken] = None
    strict_no_think: bool = False
    response_format: Optional[str] = None


@dataclass
class ChatChunk:
    request_id: str
    delta: str
    done: bool = False
    model: str = ""
    telemetry: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ChatResponse:
    request_id: str
    provider: str
    model: str
    content: str
    finish_reason: str = "stop"
    telemetry: Dict[str, Any] = field(default_factory=dict)


def strip_thinking(text: str) -> str:
    """
    Remove Qwen/reasoning `<think>...</think>` blocks and any leading reasoning
    when Ollama emits an unmatched closing `</think>` tag.
    """
    if not text:
        return ""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    if "</think>" in cleaned:
        # Handle Ollama builds that place reasoning at the start with only a closing </think>.
        cleaned = cleaned.split("</think>", 1)[1]
    if "<think>" in cleaned:
        # Unclosed <think> means generation cut off inside reasoning; never expose it.
        cleaned = cleaned.split("<think>", 1)[0]
    return cleaned.strip()


class ThinkingStreamFilter:
    """
    Incremental stream filter that suppresses `<think>...</think>` blocks and
    unmatched leading `</think>` traces across arbitrary token chunk boundaries.
    """

    def __init__(self, check_unopened_closing: bool = False) -> None:
        self._buf = ""
        self._in_think = False
        self._check_unopened_closing = check_unopened_closing
        self._resolved_initial = not check_unopened_closing

    def feed(self, piece: str) -> str:
        if not piece:
            return ""
        self._buf += piece
        out: List[str] = []

        while self._buf:
            if not self._resolved_initial:
                lower = self._buf.lower()
                if "</think>" in lower:
                    idx = lower.index("</think>")
                    self._buf = self._buf[idx + len("</think>") :].lstrip("\r\n ")
                    self._resolved_initial = True
                    continue
                if "<think>" in lower:
                    self._resolved_initial = True
                    continue
                # Hold up to a reasonable reasoning preamble only if caller opted in;
                # once clear `<think>` check isn't needed or buffer exceeds tag ambiguity, flush safely.
                if len(self._buf) < 20:
                    break
                # Without an explicit opening `<think>`, keep buffering while waiting for `</think>`
                # up to a cap so normal replies aren't held forever if model skips thinking.
                if len(self._buf) < 4000:
                    break
                self._resolved_initial = True

            if self._in_think:
                lower = self._buf.lower()
                end_idx = lower.find("</think>")
                if end_idx == -1:
                    # Keep last 8 chars in case `</think>` spans two chunks.
                    self._buf = self._buf[-8:]
                    break
                self._buf = self._buf[end_idx + len("</think>") :].lstrip("\r\n ")
                self._in_think = False
                continue

            lower = self._buf.lower()
            start_idx = lower.find("<think>")
            if start_idx != -1:
                if start_idx > 0:
                    out.append(self._buf[:start_idx])
                self._buf = self._buf[start_idx + len("<think>") :]
                self._in_think = True
                continue

            # Hold trailing partial `<think>` prefix if present at chunk boundary.
            partial = 0
            for k in range(min(7, len(self._buf)), 0, -1):
                if "<think>".startswith(self._buf[-k:].lower()):
                    partial = k
                    break
            if partial:
                out.append(self._buf[:-partial])
                self._buf = self._buf[-partial:]
                break

            out.append(self._buf)
            self._buf = ""

        return "".join(out)

    def flush(self) -> str:
        if self._in_think:
            self._buf = ""
            return ""
        rem = strip_thinking(self._buf) if self._buf else ""
        self._buf = ""
        return rem


class AIProvider(Protocol):
    name: str

    def health_check(self) -> Dict[str, Any]:
        ...

    def chat(self, request: ChatRequest) -> ChatResponse:
        ...

    def stream_chat(self, request: ChatRequest) -> Iterator[ChatChunk]:
        ...

    def embed(self, texts: List[str], model: Optional[str] = None) -> List[List[float]]:
        ...
