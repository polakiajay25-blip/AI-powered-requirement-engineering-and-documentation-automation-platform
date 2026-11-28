"""FastAPI application factory, middleware, error mapping, and server runner."""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from docuai import __version__
from docuai.api.routers import generation, projects, system
from docuai.container import ServiceContainer, get_container
from docuai.core.exceptions import (
    ConfigurationError,
    DocuAIError,
    ExportError,
    LLMError,
    LLMTimeoutError,
    LLMUnavailableError,
    NotFoundError,
    PersistenceError,
    RAGError,
    ValidationError,
)
from docuai.core.logging import get_logger

logger = get_logger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"

# Most specific classes first; the first isinstance match wins.
_STATUS_BY_ERROR: tuple[tuple[type[DocuAIError], int], ...] = (
    (ValidationError, status.HTTP_400_BAD_REQUEST),
    (NotFoundError, status.HTTP_404_NOT_FOUND),
    (LLMTimeoutError, status.HTTP_504_GATEWAY_TIMEOUT),
    (LLMUnavailableError, status.HTTP_503_SERVICE_UNAVAILABLE),
    (LLMError, status.HTTP_502_BAD_GATEWAY),
    (RAGError, status.HTTP_503_SERVICE_UNAVAILABLE),
    (PersistenceError, status.HTTP_500_INTERNAL_SERVER_ERROR),
    (ExportError, status.HTTP_500_INTERNAL_SERVER_ERROR),
    (ConfigurationError, status.HTTP_500_INTERNAL_SERVER_ERROR),
)
_CLIENT_SAFE_ERRORS = (ValidationError, NotFoundError, LLMError)
_GENERIC_ERROR_MESSAGE = "Internal server error."


def _status_for(exc: DocuAIError) -> int:
    for error_type, code in _STATUS_BY_ERROR:
        if isinstance(exc, error_type):
            return code
    return status.HTTP_500_INTERNAL_SERVER_ERROR


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DocuAIError)
    async def domain_error_handler(request: Request, exc: DocuAIError) -> JSONResponse:
        code = _status_for(exc)
        if code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
            logger.error("Request failed: %s", exc, exc_info=exc)
        detail = str(exc) if isinstance(exc, _CLIENT_SAFE_ERRORS) else _GENERIC_ERROR_MESSAGE
        return JSONResponse(
            status_code=code, content={"detail": detail, "request_id": _request_id(request)}
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled error", exc_info=exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": _GENERIC_ERROR_MESSAGE, "request_id": _request_id(request)},
        )


def _register_middleware(app: FastAPI, container: ServiceContainer) -> None:
    api_cfg = container.settings.api
    app.add_middleware(
        CORSMiddleware,
        allow_origins=api_cfg.cors_origins,
        allow_credentials=api_cfg.cors_allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers[REQUEST_ID_HEADER] = request_id
        logger.info(
            "%s %s -> %d (%.1f ms) request_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
            request_id,
        )
        return response


def create_app(container: ServiceContainer | None = None) -> FastAPI:
    """Build the FastAPI application. Pass a container to inject custom services (tests)."""
    services = container or get_container()
    api_cfg = services.settings.api

    app = FastAPI(title=api_cfg.title, description=api_cfg.description, version=__version__)
    app.state.container = services

    _register_middleware(app, services)
    _register_error_handlers(app)

    app.include_router(system.router)
    app.include_router(generation.router, prefix=api_cfg.prefix)
    app.include_router(projects.router, prefix=api_cfg.prefix)
    return app


def run() -> None:
    """Serve the API with Uvicorn using configured host, port, and workers."""
    import uvicorn

    settings = get_container().settings
    uvicorn.run(
        "docuai.api.app:create_app",
        factory=True,
        host=settings.api.host,
        port=settings.api.port,
        workers=settings.api.workers,
        log_level=settings.logging.level.lower(),
    )
