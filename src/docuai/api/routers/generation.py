"""Documentation generation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, status

from docuai.api.dependencies import PipelineDep
from docuai.api.schemas import (
    AnalysisResponse,
    ArtifactsSchema,
    ErrorResponse,
    GenerationResponse,
    ProjectRequest,
    RequirementsResponse,
)

_ERRORS: dict[int | str, dict[str, object]] = {
    status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse, "description": "Invalid project idea"},
    status.HTTP_502_BAD_GATEWAY: {"model": ErrorResponse, "description": "LLM error"},
    status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse, "description": "LLM offline"},
    status.HTTP_504_GATEWAY_TIMEOUT: {"model": ErrorResponse, "description": "LLM timeout"},
}

router = APIRouter(prefix="/generation", tags=["Generation"], responses=_ERRORS)


@router.post("/analysis", response_model=AnalysisResponse)
def analyze(req: ProjectRequest, pipeline: PipelineDep) -> AnalysisResponse:
    """Run the business analyst agent only."""
    return AnalysisResponse(analysis=pipeline.analyze(req.project_idea))


@router.post("/requirements", response_model=RequirementsResponse)
def requirements(req: ProjectRequest, pipeline: PipelineDep) -> RequirementsResponse:
    """Run the RAG-augmented requirement engineering agent only."""
    return RequirementsResponse(requirements=pipeline.generate_requirements(req.project_idea))


@router.post("/full", response_model=GenerationResponse, status_code=status.HTTP_201_CREATED)
def generate_all(req: ProjectRequest, pipeline: PipelineDep) -> GenerationResponse:
    """Run the full multi-agent pipeline and persist the resulting project."""
    result = pipeline.generate_all(req.project_idea, persist=True)
    return GenerationResponse(
        project_id=result.project_id,
        project_name=result.project_name,
        artifacts=ArtifactsSchema.from_domain(result.artifacts),
    )
