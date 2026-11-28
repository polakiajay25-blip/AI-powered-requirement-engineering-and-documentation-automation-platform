"""Resilient Ollama client with network-level timeouts, bounded retries, and health checks."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import httpx

from docuai.config.settings import LLMSettings
from docuai.core.exceptions import LLMError, LLMTimeoutError, LLMUnavailableError
from docuai.core.logging import get_logger

logger = get_logger(__name__)

_HEALTH_ENDPOINT = "/api/tags"
_SERVER_ERROR_THRESHOLD = 500


@runtime_checkable
class TextGenerator(Protocol):
    """Minimal interface any LLM backend must satisfy (LangChain runnables comply)."""

    def invoke(self, input: str) -> object: ...  # noqa: A002 - mirrors LangChain signature


@dataclass(frozen=True)
class LLMHealth:
    """Connectivity status for the configured LLM server."""

    reachable: bool
    base_url: str
    configured_model: str
    configured_model_available: bool
    available_models: list[str] = field(default_factory=list)
    error: str = ""


def _model_matches(candidate: str, target: str) -> bool:
    """Treat ``llama3.2`` and ``llama3.2:latest`` as the same model."""
    if candidate == target:
        return True
    if ":" not in target:
        return candidate.split(":", 1)[0] == target and candidate.endswith(":latest")
    return False


def _default_backend_factory(cfg: LLMSettings) -> TextGenerator:
    from langchain_ollama import OllamaLLM  # Imported lazily to keep startup light.

    return OllamaLLM(
        model=cfg.model,
        base_url=cfg.base_url,
        temperature=cfg.temperature,
        top_k=cfg.top_k,
        top_p=cfg.top_p,
        num_predict=cfg.num_predict,
        num_ctx=cfg.num_ctx,
        repeat_penalty=cfg.repeat_penalty,
        keep_alive=cfg.keep_alive,
        client_kwargs={"timeout": cfg.timeout_seconds},
    )


class LLMClient:
    """Thread-safe facade over an LLM backend.

    * The backend is created lazily on first use.
    * Timeouts are enforced by the HTTP client, so a stalled request is actually aborted.
    * Only transient failures (connection errors, timeouts, HTTP 5xx) are retried, with
      exponential backoff. Non-transient failures surface immediately.
    """

    def __init__(
        self,
        cfg: LLMSettings,
        backend: TextGenerator | None = None,
        backend_factory: Callable[[LLMSettings], TextGenerator] = _default_backend_factory,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._cfg = cfg
        self._backend = backend
        self._backend_factory = backend_factory
        self._sleep = sleep
        self._lock = threading.Lock()

    @property
    def model(self) -> str:
        return self._cfg.model

    def _get_backend(self) -> TextGenerator:
        if self._backend is None:
            with self._lock:
                if self._backend is None:
                    logger.info(
                        "Initializing LLM backend provider=%s model=%s base_url=%s",
                        self._cfg.provider,
                        self._cfg.model,
                        self._cfg.base_url,
                    )
                    self._backend = self._backend_factory(self._cfg)
        return self._backend

    def check_health(self) -> LLMHealth:
        """Probe the Ollama tags endpoint for reachability and model availability."""
        cfg = self._cfg
        try:
            response = httpx.get(
                f"{cfg.base_url}{_HEALTH_ENDPOINT}", timeout=cfg.health_timeout_seconds
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            return LLMHealth(
                reachable=False,
                base_url=cfg.base_url,
                configured_model=cfg.model,
                configured_model_available=False,
                error=str(exc) or type(exc).__name__,
            )

        models = [
            str(m["name"])
            for m in (payload.get("models") or [])
            if isinstance(m, dict) and m.get("name")
        ]
        return LLMHealth(
            reachable=True,
            base_url=cfg.base_url,
            configured_model=cfg.model,
            configured_model_available=any(_model_matches(m, cfg.model) for m in models),
            available_models=models,
        )

    def invoke(self, prompt: str) -> str:
        """Generate text for ``prompt``; raises an :class:`LLMError` subclass on failure."""
        if not prompt.strip():
            raise LLMError("Refusing to invoke the LLM with an empty prompt.")

        attempts = self._cfg.max_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                result = self._get_backend().invoke(prompt)
            except Exception as exc:
                error = self._classify(exc)
                retryable = isinstance(error, (LLMTimeoutError, LLMUnavailableError))
                if not retryable or attempt >= attempts:
                    logger.error("LLM invocation failed after %d attempt(s): %s", attempt, error)
                    raise error from exc
                delay = self._cfg.retry_backoff_seconds * (2 ** (attempt - 1))
                logger.warning(
                    "LLM attempt %d/%d failed (%s); retrying in %.1fs",
                    attempt,
                    attempts,
                    error,
                    delay,
                )
                self._sleep(delay)
                continue

            text = str(result or "").strip()
            if not text:
                raise LLMError(f"Model '{self._cfg.model}' returned an empty response.")
            return text

        raise LLMError("LLM invocation exhausted all attempts.")  # pragma: no cover

    def _classify(self, exc: Exception) -> LLMError:
        cfg = self._cfg
        if isinstance(exc, LLMError):
            return exc
        if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
            return LLMTimeoutError(
                f"Model '{cfg.model}' did not respond within {cfg.timeout_seconds:g}s."
            )
        if isinstance(exc, (httpx.TransportError, ConnectionError)):
            return LLMUnavailableError(
                f"Cannot reach the LLM server at {cfg.base_url}. "
                "Verify Ollama is running and DOCUAI_LLM__BASE_URL is correct."
            )
        status = getattr(exc, "status_code", None)
        if isinstance(status, int):
            if status >= _SERVER_ERROR_THRESHOLD:
                return LLMUnavailableError(f"LLM server error ({status}): {exc}")
            if status == httpx.codes.NOT_FOUND:
                return LLMError(
                    f"Model '{cfg.model}' is not available on {cfg.base_url}. "
                    f"Run `ollama pull {cfg.model}` or change DOCUAI_LLM__MODEL."
                )
        return LLMError(f"LLM invocation failed: {exc}")
