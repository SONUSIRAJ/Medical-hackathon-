"""
Local Ollama AI Provider optimized for Apple Silicon (16 GB unified memory).

Features:
- Localhost-bound Ollama HTTP client (never exposes Ollama admin APIs).
- Streaming & non-streaming `/api/chat` with conversation history and system instructions.
- `/api/embed` support for `nomic-embed-text` (768-dim).
- Think-output suppression & stripping so internal reasoning never leaks to users.
- Concurrency limiter (`OLLAMA_NUM_PARALLEL=1` by default), timeouts, bounded retries,
  and cooperative request cancellation.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any, Dict, Iterator, List, Optional
from urllib.parse import urlparse

import httpx

from app.ai.providers.base import (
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
from app.config import settings

logger = logging.getLogger("subrosa.ai.ollama")


def _validate_local_base_url(url: str) -> str:
    cleaned = url.rstrip("/")
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ProviderUnavailableError(
            "Local AI provider must stay bound to localhost for patient privacy.",
            detail=f"Rejected non-local Ollama host: {host}",
        )
    return cleaned


class OllamaProvider:
    name = "ollama"

    def __init__(self) -> None:
        self.base_url = _validate_local_base_url(settings.ollama_base_url)
        self.default_model = settings.ollama_model
        self.default_embed_model = settings.ollama_embed_model
        self.default_ctx = max(1024, int(settings.ollama_context_length))
        self.max_retries = max(0, int(settings.ollama_max_retries))
        self.default_timeout = max(5.0, float(settings.ollama_timeout_seconds))
        self._semaphore = threading.BoundedSemaphore(max(1, int(settings.ollama_num_parallel)))

    def _build_messages(self, req: ChatRequest) -> List[Dict[str, str]]:
        disable_think = (
            settings.ollama_disable_thinking
            if req.disable_thinking is None
            else req.disable_thinking
        )
        msgs: List[Dict[str, str]] = []
        sys_text = req.system_prompt.strip()
        if disable_think:
            brevity_instruction = "CRITICAL: Keep internal reasoning brief (under 80 words, in English only). Close </think> quickly and output your final user response immediately."
            if "/no_think" not in sys_text:
                sys_text = f"/no_think\n{sys_text}\n{brevity_instruction}".strip()
            elif brevity_instruction not in sys_text:
                sys_text = f"{sys_text}\n{brevity_instruction}".strip()
        if sys_text:
            msgs.append({"role": "system", "content": sys_text})
        for m in req.messages:
            if m.role in ("system", "user", "assistant") and m.content.strip():
                msgs.append({"role": m.role, "content": m.content})
        return msgs

    def _build_payload(self, req: ChatRequest, stream: bool) -> Dict[str, Any]:
        model = req.model or self.default_model
        ctx = req.context_length or self.default_ctx
        disable_think = (
            settings.ollama_disable_thinking
            if req.disable_thinking is None
            else req.disable_thinking
        )
        # Non-Latin scripts (Telugu/Hindi) expand to more tokens inside message.thinking;
        # a 6144 output floor inside num_ctx=8192 leaves room for content after thinking.
        if req.strict_no_think:
            token_budget = max(256, int(req.max_tokens or 1024))
            think_opt: Any = False
        else:
            token_budget = max(6144, int(req.max_tokens or 1024))
            think_opt = "low" if disable_think else True

        payload: Dict[str, Any] = {
            "model": model,
            "messages": self._build_messages(req),
            "think": think_opt,
            "stream": stream,
            "options": {
                "num_ctx": ctx,
                "temperature": req.temperature,
                "num_predict": token_budget,
            },
        }
        if req.response_format:
            payload["format"] = req.response_format
        return payload

    def health_check(self) -> Dict[str, Any]:
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=3.0) as client:
                tags_resp = client.get(f"{self.base_url}/api/tags")
                tags_resp.raise_for_status()
                tags_data = tags_resp.json()
                ps_data: Dict[str, Any] = {}
                try:
                    ps_resp = client.get(f"{self.base_url}/api/ps")
                    if ps_resp.status_code == 200:
                        ps_data = ps_resp.json()
                except Exception:
                    ps_data = {}
        except Exception as exc:
            return {
                "provider": self.name,
                "status": "unavailable",
                "reachable": False,
                "base_url": self.base_url,
                "model": self.default_model,
                "model_available": False,
                "embed_model": self.default_embed_model,
                "embed_model_available": False,
                "loaded_models": [],
                "context_length": self.default_ctx,
                "num_parallel": int(settings.ollama_num_parallel),
                "error": f"Local Ollama server unreachable: {exc}",
            }

        models = tags_data.get("models", []) if isinstance(tags_data, dict) else []
        model_names = [m.get("name", "") for m in models if isinstance(m, dict)]

        def _has_model(target: str) -> bool:
            base = target.split(":")[0]
            return any(n == target or n == f"{target}:latest" or n.split(":")[0] == base for n in model_names)

        loaded = [
            {
                "name": m.get("name"),
                "size_bytes": m.get("size"),
                "size_vram_bytes": m.get("size_vram"),
                "context_length": m.get("context_length"),
            }
            for m in (ps_data.get("models", []) if isinstance(ps_data, dict) else [])
            if isinstance(m, dict)
        ]

        chat_ok = _has_model(self.default_model)
        embed_ok = _has_model(self.default_embed_model)
        return {
            "provider": self.name,
            "status": "ready" if chat_ok else "model_missing",
            "reachable": True,
            "base_url": self.base_url,
            "model": self.default_model,
            "model_available": chat_ok,
            "embed_model": self.default_embed_model,
            "embed_model_available": embed_ok,
            "installed_models": model_names,
            "loaded_models": loaded,
            "context_length": self.default_ctx,
            "num_parallel": int(settings.ollama_num_parallel),
            "check_latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    def _raise_for_http_error(self, status: int, body_text: str, model: str) -> None:
        if status == 404 or "not found" in body_text.lower():
            raise ModelUnavailableError(
                f"Local AI model '{model}' is not available in Ollama. Run: ollama pull {model}",
                detail=body_text[:300],
            )
        raise ProviderUnavailableError(
            f"Local AI server returned HTTP {status}.",
            detail=body_text[:300],
        )

    def chat(self, request: ChatRequest) -> ChatResponse:
        model = request.model or self.default_model
        timeout = request.timeout_seconds or self.default_timeout
        payload = self._build_payload(request, stream=False)
        cancel_token = request.cancel_token

        if cancel_token and cancel_token.is_cancelled:
            raise GenerationCancelledError("Generation was cancelled before starting.")

        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            if cancel_token and cancel_token.is_cancelled:
                raise GenerationCancelledError("Generation was cancelled.")
            t0 = time.perf_counter()
            try:
                with self._semaphore:
                    with httpx.Client(timeout=timeout) as client:
                        if cancel_token:
                            cancel_token.register_callback(client.close)
                        resp = client.post(f"{self.base_url}/api/chat", json=payload)
                if cancel_token and cancel_token.is_cancelled:
                    raise GenerationCancelledError("Generation cancelled by user.")
                if resp.status_code >= 400:
                    self._raise_for_http_error(resp.status_code, resp.text, model)
                try:
                    data = resp.json()
                except Exception as exc:
                    raise MalformedResponseError("Local AI returned malformed JSON.", detail=str(exc)) from exc

                msg = data.get("message")
                if not isinstance(msg, dict) or "content" not in msg:
                    raise MalformedResponseError("Local AI response missing 'message.content'.")

                content = strip_thinking(str(msg.get("content") or ""))
                if not content:
                    empty_err = MalformedResponseError(
                        "Local AI produced an empty user-facing answer.",
                        detail="Empty content after stripping reasoning block.",
                    )
                    # If reasoning exhausted num_predict (done_reason=length), allow a bounded retry.
                    if data.get("done_reason") == "length" and attempt < self.max_retries:
                        last_exc = empty_err
                        time.sleep(0.3 * (attempt + 1))
                        continue
                    raise empty_err

                eval_count = int(data.get("eval_count") or 0)
                eval_ns = int(data.get("eval_duration") or 0)
                tps = round(eval_count / (eval_ns / 1e9), 2) if eval_count and eval_ns else None
                telemetry = {
                    "total_duration_ms": round(float(data.get("total_duration") or 0) / 1e6, 1)
                    or round((time.perf_counter() - t0) * 1000, 1),
                    "load_duration_ms": round(float(data.get("load_duration") or 0) / 1e6, 1),
                    "prompt_eval_count": int(data.get("prompt_eval_count") or 0),
                    "eval_count": eval_count,
                    "tokens_per_sec": tps,
                    "attempts": attempt + 1,
                }
                return ChatResponse(
                    request_id=request.request_id,
                    provider=f"{self.name}:{model}",
                    model=model,
                    content=content,
                    finish_reason=str(data.get("done_reason") or "stop"),
                    telemetry=telemetry,
                )
            except (GenerationCancelledError, ModelUnavailableError, MalformedResponseError):
                raise
            except httpx.TimeoutException as exc:
                last_exc = GenerationTimeoutError(
                    f"Local AI timed out after {timeout:.0f}s while generating a response.",
                    detail=str(exc),
                )
            except (httpx.ConnectError, httpx.NetworkError) as exc:
                last_exc = ProviderUnavailableError(
                    "Local Ollama service is not running or unreachable at 127.0.0.1:11434.",
                    detail=str(exc),
                )
            except httpx.HTTPError as exc:
                if cancel_token and cancel_token.is_cancelled:
                    raise GenerationCancelledError("Generation cancelled by user.") from exc
                last_exc = ProviderUnavailableError("Local AI HTTP transport error.", detail=str(exc))

            if attempt < self.max_retries:
                time.sleep(0.3 * (attempt + 1))

        assert last_exc is not None
        raise last_exc

    def stream_chat(self, request: ChatRequest) -> Iterator[ChatChunk]:
        model = request.model or self.default_model
        timeout = request.timeout_seconds or self.default_timeout
        payload = self._build_payload(request, stream=True)
        cancel_token = request.cancel_token

        if cancel_token and cancel_token.is_cancelled:
            raise GenerationCancelledError("Generation cancelled before starting.")

        t0 = time.perf_counter()
        first_token_ms: Optional[float] = None
        think_filter = ThinkingStreamFilter(check_unopened_closing=False)

        with self._semaphore:
            try:
                with httpx.Client(timeout=timeout) as client:
                    if cancel_token:
                        cancel_token.register_callback(client.close)
                    with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
                        if resp.status_code >= 400:
                            body = resp.read().decode("utf-8", errors="ignore")
                            self._raise_for_http_error(resp.status_code, body, model)

                        for raw_line in resp.iter_lines():
                            if cancel_token and cancel_token.is_cancelled:
                                raise GenerationCancelledError("Generation cancelled by user.")
                            if not raw_line:
                                continue
                            try:
                                item = json.loads(raw_line)
                            except Exception as exc:
                                raise MalformedResponseError("Malformed streaming chunk from Ollama.", detail=str(exc)) from exc

                            msg = item.get("message") or {}
                            raw_delta = str(msg.get("content") or "")
                            filtered = think_filter.feed(raw_delta)
                            if filtered:
                                if first_token_ms is None:
                                    first_token_ms = round((time.perf_counter() - t0) * 1000, 1)
                                yield ChatChunk(
                                    request_id=request.request_id,
                                    delta=filtered,
                                    done=False,
                                    model=model,
                                )

                            if item.get("done"):
                                tail = think_filter.flush()
                                eval_count = int(item.get("eval_count") or 0)
                                eval_ns = int(item.get("eval_duration") or 0)
                                tps = round(eval_count / (eval_ns / 1e9), 2) if eval_count and eval_ns else None
                                yield ChatChunk(
                                    request_id=request.request_id,
                                    delta=tail,
                                    done=True,
                                    model=model,
                                    telemetry={
                                        "first_token_ms": first_token_ms,
                                        "total_duration_ms": round((time.perf_counter() - t0) * 1000, 1),
                                        "eval_count": eval_count,
                                        "tokens_per_sec": tps,
                                    },
                                )
                                return
            except (GenerationCancelledError, ModelUnavailableError, MalformedResponseError):
                raise
            except httpx.TimeoutException as exc:
                raise GenerationTimeoutError(
                    f"Local AI stream timed out after {timeout:.0f}s.",
                    detail=str(exc),
                ) from exc
            except (httpx.ConnectError, httpx.NetworkError) as exc:
                raise ProviderUnavailableError(
                    "Local Ollama service is not running or unreachable.",
                    detail=str(exc),
                ) from exc
            except httpx.HTTPError as exc:
                if cancel_token and cancel_token.is_cancelled:
                    raise GenerationCancelledError("Generation cancelled by user.") from exc
                raise ProviderUnavailableError("Local AI streaming transport error.", detail=str(exc)) from exc

    def embed(self, texts: List[str], model: Optional[str] = None) -> List[List[float]]:
        if not texts:
            return []
        embed_model = model or self.default_embed_model
        try:
            with httpx.Client(timeout=30.0) as client:
                resp = client.post(
                    f"{self.base_url}/api/embed",
                    json={"model": embed_model, "input": texts},
                )
            if resp.status_code >= 400:
                self._raise_for_http_error(resp.status_code, resp.text, embed_model)
            data = resp.json()
            vectors = data.get("embeddings")
            if not isinstance(vectors, list) or len(vectors) != len(texts):
                raise MalformedResponseError("Embedding response count mismatch.")
            return vectors
        except (ModelUnavailableError, MalformedResponseError):
            raise
        except httpx.TimeoutException as exc:
            raise GenerationTimeoutError("Local embedding request timed out.", detail=str(exc)) from exc
        except Exception as exc:
            raise ProviderUnavailableError("Local Ollama embedding service unreachable.", detail=str(exc)) from exc
