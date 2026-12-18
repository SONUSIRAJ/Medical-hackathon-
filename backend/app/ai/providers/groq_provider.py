"""
Groq Cloud Provider for ADITYA (Phase 3+).

Uses the OpenAI-compatible Groq API for fast inference when explicitly enabled
via `cloud_ai_enabled=True`, `groq_enabled=True`, and `GROQ_API_KEY`.

Security:
- API key read from env/config only — never hard-coded or logged.
- Patient data is sent over HTTPS only when cloud opt-in flags are enabled.
- `strip_thinking` and `ThinkingStreamFilter` applied for safety.
- Provider name exposed in telemetry for audit visibility.

Model notes:
- `llama-3.3-70b-versatile` was deprecated June 17, 2026 and shut down August 16, 2026.
- Default model is `openai/gpt-oss-20b` (cost/speed), with `openai/gpt-oss-120b` available.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, Iterator, List, Optional

import httpx

from app.ai.providers.base import (
    AIProviderError,
    CancellationToken,
    ChatChunk,
    ChatRequest,
    ChatResponse,
    GenerationCancelledError,
    GenerationTimeoutError,
    MalformedResponseError,
    ModelUnavailableError,
    ProviderUnavailableError,
    ThinkingStreamFilter,
    strip_thinking,
)

logger = logging.getLogger("subrosa.ai.groq")

GROQ_API_BASE = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-20b"
SUPPORTED_MODELS = [
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
]
MAX_RETRY_DELAY_SECONDS = 8.0


def _parse_retry_after(header_value: Optional[str]) -> Optional[float]:
    if not header_value:
        return None
    try:
        delay = float(header_value.strip())
        return delay if delay >= 0 else None
    except ValueError:
        return None


def _sleep_with_cancel(delay: float, cancel_token: Optional[CancellationToken]) -> None:
    """Sleep in short slices so cooperative cancellation aborts promptly."""
    if delay <= 0:
        return
    end = time.monotonic() + delay
    while True:
        if cancel_token and cancel_token.is_cancelled:
            raise GenerationCancelledError("Generation cancelled by user.")
        remaining = end - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(0.1, remaining))


class GroqProvider:
    """
    OpenAI-compatible Groq inference provider.

    Implements `chat` / `stream_chat` / `embed` / `health_check` matching `AIProvider`.
    """

    name = "groq"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 60.0,
        max_retries: int = 2,
    ) -> None:
        from app.config import settings

        self._api_key = api_key if api_key is not None else settings.groq_api_key
        self._model = model or getattr(settings, "groq_model", DEFAULT_MODEL)
        self._timeout = max(5.0, float(timeout))
        self._max_retries = max(0, int(max_retries))
        self._base_url = GROQ_API_BASE

        if not self._api_key:
            logger.warning(
                "GroqProvider initialised without an API key — set GROQ_API_KEY in local .env to enable."
            )

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def _build_messages(self, req: ChatRequest) -> List[Dict[str, str]]:
        msgs: List[Dict[str, str]] = []
        if req.system_prompt and req.system_prompt.strip():
            sys_text = req.system_prompt.strip()
            for prefix in ("/no_think\n", "/no_think"):
                if sys_text.startswith(prefix):
                    sys_text = sys_text[len(prefix):].strip()
            brevity = (
                "CRITICAL: Keep internal reasoning brief (under 80 words). "
                "Close </think> quickly and output your final user response immediately."
            )
            sys_text = sys_text.replace(brevity, "").strip()
            msgs.append({"role": "system", "content": sys_text})
        for m in req.messages:
            if m.role in ("system", "user", "assistant") and m.content.strip():
                msgs.append({"role": m.role, "content": m.content})
        return msgs

    def _build_payload(self, req: ChatRequest, stream: bool) -> Dict[str, Any]:
        # Ignore local Ollama model names if passed via a generic request.
        model = req.model if req.model and req.model != "qwen3:4b" else self._model
        max_tokens = min(int(req.max_tokens or 1024), 8192)
        return {
            "model": model,
            "messages": self._build_messages(req),
            "max_tokens": max_tokens,
            "temperature": req.temperature,
            "stream": stream,
        }

    def _raise_non_retryable_http(self, status_code: int, body_text: str, model: str) -> None:
        if status_code == 401:
            raise ProviderUnavailableError(
                "Groq API key is invalid or expired. Update GROQ_API_KEY in local .env.",
                detail=f"HTTP 401: {body_text[:200]}",
            )
        if status_code == 404:
            raise ModelUnavailableError(
                f"Groq model '{model}' is unavailable or not found.",
                detail=f"HTTP 404: {body_text[:200]}",
            )
        if status_code == 400:
            raise AIProviderError(
                "Groq rejected the request (HTTP 400).",
                detail=body_text[:300],
            )
        if status_code == 503:
            raise ProviderUnavailableError(
                "Groq service is temporarily unavailable (HTTP 503).",
                detail=body_text[:200],
            )
        raise AIProviderError(
            f"Groq API error (HTTP {status_code}). Please try again.",
            detail=body_text[:300],
        )

    def health_check(self) -> Dict[str, Any]:
        if not self._api_key:
            return {
                "provider": self.name,
                "status": "unconfigured",
                "reachable": False,
                "model": self._model,
                "model_available": False,
                "embed_model_available": False,
                "error": "No GROQ_API_KEY configured",
            }
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(f"{self._base_url}/models", headers=self._headers())
            resp.raise_for_status()
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
            data = resp.json()
            models = [m.get("id", "") for m in data.get("data", []) if isinstance(m, dict)]
            model_ok = self._model in models
            return {
                "provider": self.name,
                "status": "ready" if model_ok else "model_missing",
                "reachable": True,
                "model": self._model,
                "model_available": model_ok,
                "embed_model_available": False,
                "available_models": models[:15],
                "check_latency_ms": elapsed_ms,
            }
        except Exception as exc:
            return {
                "provider": self.name,
                "status": "unavailable",
                "reachable": False,
                "model": self._model,
                "model_available": False,
                "embed_model_available": False,
                "error": str(exc),
            }

    def chat(self, request: ChatRequest) -> ChatResponse:
        """Synchronous chat completion via Groq API with bounded retries and cancellation."""
        if not self._api_key:
            raise ProviderUnavailableError(
                "Groq API key is not configured. Set GROQ_API_KEY in local .env.",
                detail="GROQ_API_KEY missing",
            )

        cancel_token = request.cancel_token
        if cancel_token and cancel_token.is_cancelled:
            raise GenerationCancelledError("Generation was cancelled before starting.")

        timeout = float(request.timeout_seconds or self._timeout)
        deadline = time.monotonic() + timeout
        payload = self._build_payload(request, stream=False)
        model = str(payload["model"])
        last_exc: Optional[Exception] = None

        for attempt in range(self._max_retries + 1):
            if cancel_token and cancel_token.is_cancelled:
                raise GenerationCancelledError("Generation was cancelled.")

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise GenerationTimeoutError(
                    f"Groq API timed out after {timeout:.0f}s.",
                    detail="Overall timeout budget exhausted",
                )

            t0 = time.perf_counter()
            retry_delay: Optional[float] = None
            try:
                with httpx.Client(timeout=remaining) as client:
                    if cancel_token:
                        cancel_token.register_callback(client.close)
                    resp = client.post(
                        f"{self._base_url}/chat/completions",
                        headers=self._headers(),
                        json=payload,
                    )

                if cancel_token and cancel_token.is_cancelled:
                    raise GenerationCancelledError("Generation cancelled by user.")

                if resp.status_code == 429:
                    last_exc = ProviderUnavailableError(
                        "Groq rate limit reached. Please wait a moment and try again.",
                        detail=f"HTTP 429: {resp.text[:200]}",
                    )
                    if attempt >= self._max_retries:
                        raise last_exc
                    parsed_delay = _parse_retry_after(resp.headers.get("Retry-After"))
                    backoff = min(MAX_RETRY_DELAY_SECONDS, 0.5 * (2**attempt))
                    retry_delay = min(MAX_RETRY_DELAY_SECONDS, parsed_delay if parsed_delay is not None else backoff)
                elif resp.status_code >= 400:
                    # 400, 401, 404, 503, etc. are not retried automatically.
                    self._raise_non_retryable_http(resp.status_code, resp.text, model)
                else:
                    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
                    try:
                        data = resp.json()
                        choice = data["choices"][0]
                        raw_content = choice["message"].get("content") or ""
                    except (KeyError, IndexError, ValueError, TypeError) as exc:
                        raise MalformedResponseError(
                            "Groq returned an unexpected response format.",
                            detail=str(exc),
                        ) from exc

                    content = strip_thinking(raw_content)
                    if not content.strip():
                        raise MalformedResponseError(
                            "Groq returned an empty user-facing response.",
                            detail="Empty content after strip_thinking",
                        )

                    usage = data.get("usage") or {}
                    model_used = data.get("model", model)
                    return ChatResponse(
                        request_id=request.request_id,
                        provider=f"groq:{model_used}",
                        model=model_used,
                        content=content,
                        finish_reason=choice.get("finish_reason", "stop"),
                        telemetry={
                            "total_duration_ms": elapsed_ms,
                            "prompt_tokens": usage.get("prompt_tokens"),
                            "completion_tokens": usage.get("completion_tokens"),
                            "eval_count": usage.get("completion_tokens"),
                            "total_tokens": usage.get("total_tokens"),
                            "attempts": attempt + 1,
                        },
                    )
            except (GenerationCancelledError, ModelUnavailableError, MalformedResponseError):
                raise
            except AIProviderError as exc:
                if resp_is_429 := (retry_delay is not None):
                    _ = resp_is_429
                else:
                    raise exc
            except httpx.TimeoutException as exc:
                last_exc = GenerationTimeoutError(
                    f"Groq API timed out after {timeout:.0f}s.",
                    detail=str(exc),
                )
                retry_delay = min(MAX_RETRY_DELAY_SECONDS, 0.5 * (2**attempt))
            except (httpx.ConnectError, httpx.NetworkError) as exc:
                if cancel_token and cancel_token.is_cancelled:
                    raise GenerationCancelledError("Generation cancelled by user.") from exc
                last_exc = ProviderUnavailableError(
                    "Cannot reach Groq API — check your internet connection.",
                    detail=str(exc),
                )
                retry_delay = min(MAX_RETRY_DELAY_SECONDS, 0.5 * (2**attempt))
            except httpx.HTTPError as exc:
                if cancel_token and cancel_token.is_cancelled:
                    raise GenerationCancelledError("Generation cancelled by user.") from exc
                last_exc = ProviderUnavailableError("Groq HTTP transport error.", detail=str(exc))
                retry_delay = min(MAX_RETRY_DELAY_SECONDS, 0.5 * (2**attempt))

            if attempt < self._max_retries and retry_delay is not None:
                budget_left = deadline - time.monotonic()
                if budget_left <= retry_delay + 0.25:
                    assert last_exc is not None
                    raise last_exc
                _sleep_with_cancel(retry_delay, cancel_token)

        assert last_exc is not None
        raise last_exc

    def stream_chat(self, request: ChatRequest) -> Iterator[ChatChunk]:
        """Server-sent-event streaming chat via Groq API with cooperative cancellation."""
        if not self._api_key:
            raise ProviderUnavailableError(
                "Groq API key is not configured. Set GROQ_API_KEY in local .env.",
                detail="GROQ_API_KEY missing",
            )

        cancel_token = request.cancel_token
        if cancel_token and cancel_token.is_cancelled:
            raise GenerationCancelledError("Generation cancelled before starting.")

        timeout = float(request.timeout_seconds or self._timeout)
        payload = self._build_payload(request, stream=True)
        model = str(payload["model"])
        think_filter = ThinkingStreamFilter(check_unopened_closing=False)
        t0 = time.perf_counter()
        first_token_ms: Optional[float] = None
        total_chunks = 0

        try:
            with httpx.Client(timeout=timeout) as client:
                if cancel_token:
                    cancel_token.register_callback(client.close)
                with client.stream(
                    "POST",
                    f"{self._base_url}/chat/completions",
                    headers=self._headers(),
                    json=payload,
                ) as resp:
                    if resp.status_code == 429:
                        body = resp.read().decode("utf-8", errors="ignore")
                        raise ProviderUnavailableError(
                            "Groq rate limit reached. Please wait a moment and try again.",
                            detail=f"HTTP 429: {body[:200]}",
                        )
                    if resp.status_code >= 400:
                        body = resp.read().decode("utf-8", errors="ignore")
                        self._raise_non_retryable_http(resp.status_code, body, model)

                    for line in resp.iter_lines():
                        if cancel_token and cancel_token.is_cancelled:
                            raise GenerationCancelledError("Generation cancelled by user.")
                        if not line or not line.startswith("data: "):
                            continue
                        raw = line[6:].strip()
                        if raw == "[DONE]":
                            break
                        try:
                            chunk_data = json.loads(raw)
                            choice = chunk_data["choices"][0]
                            delta = choice.get("delta") or {}
                            piece = delta.get("content") or ""
                            finish = choice.get("finish_reason")
                        except Exception:
                            continue

                        if piece:
                            filtered = think_filter.feed(piece)
                            if filtered:
                                if first_token_ms is None:
                                    first_token_ms = round((time.perf_counter() - t0) * 1000, 1)
                                total_chunks += 1
                                yield ChatChunk(
                                    request_id=request.request_id,
                                    delta=filtered,
                                    done=False,
                                    model=model,
                                )

                        if finish:
                            tail = think_filter.flush()
                            elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
                            yield ChatChunk(
                                request_id=request.request_id,
                                delta=tail,
                                done=True,
                                model=model,
                                telemetry={
                                    "first_token_ms": first_token_ms,
                                    "total_duration_ms": elapsed_ms,
                                    "eval_count": total_chunks,
                                },
                            )
                            return

                    # Stream ended via [DONE] without an explicit finish_reason chunk
                    tail = think_filter.flush()
                    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
                    yield ChatChunk(
                        request_id=request.request_id,
                        delta=tail,
                        done=True,
                        model=model,
                        telemetry={
                            "first_token_ms": first_token_ms,
                            "total_duration_ms": elapsed_ms,
                            "eval_count": total_chunks,
                        },
                    )
        except (GenerationCancelledError, ModelUnavailableError, MalformedResponseError):
            raise
        except AIProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise GenerationTimeoutError(
                f"Groq stream timed out after {timeout:.0f}s.",
                detail=str(exc),
            ) from exc
        except (httpx.ConnectError, httpx.NetworkError) as exc:
            if cancel_token and cancel_token.is_cancelled:
                raise GenerationCancelledError("Generation cancelled by user.") from exc
            raise ProviderUnavailableError(
                "Cannot reach Groq API — check your internet connection.",
                detail=str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            if cancel_token and cancel_token.is_cancelled:
                raise GenerationCancelledError("Generation cancelled by user.") from exc
            raise ProviderUnavailableError(
                "Groq streaming transport error.",
                detail=str(exc),
            ) from exc

    def embed(self, texts: List[str], model: Optional[str] = None) -> List[List[float]]:
        """Groq does not offer an embeddings endpoint; use local Ollama embeddings."""
        raise ProviderUnavailableError(
            "Groq does not support embeddings. Use local Ollama for embedding.",
            detail="Groq has no /embeddings endpoint",
        )
