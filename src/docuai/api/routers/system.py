"""Liveness and readiness probes."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from docuai import __version__
from docuai.api.dependencies import LLMDep, RepositoryDep, SettingsDep
from docuai.api.schemas import LivenessResponse, ReadinessResponse
from docuai.core.exceptions import PersistenceError
from docuai.core.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(tags=["System"])


@router.get("/health", response_model=LivenessResponse)
def liveness(settings: SettingsDep) -> LivenessResponse:
    """Process is up. Performs no dependency checks (safe for frequent probing)."""
    return LivenessResponse(service=settings.api.title, version=__version__)


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
def readiness(
    response: Response, settings: SettingsDep, llm: LLMDep, repo: RepositoryDep
) -> ReadinessResponse:
    """Dependencies reachable: LLM server, configured model, and database."""
    health = llm.check_health()
    try:
        repo.ensure_schema()
        database_ok = True
    except PersistenceError as exc:
        logger.warning("Readiness: database check failed: %s", exc)
        database_ok = False

    ready = health.reachable and health.configured_model_available and database_ok
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status="ready" if ready else "degraded",
        version=__version__,
        llm_reachable=health.reachable,
        llm_base_url=health.base_url,
        configured_model=health.configured_model,
        model_available=health.configured_model_available,
        database_ok=database_ok,
        rag_enabled=settings.rag.enabled,
    )
