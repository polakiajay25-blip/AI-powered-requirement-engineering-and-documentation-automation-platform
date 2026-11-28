"""Pydantic request/response schemas for the REST API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from docuai.domain.models import DashboardStats, ProjectArtifacts, ProjectRecord, ProjectSummary


class _Schema(BaseModel):
    model_config = ConfigDict(frozen=True)


class ProjectRequest(_Schema):
    project_idea: str = Field(
        ..., min_length=1, description="Software project idea or specification."
    )


class ErrorResponse(_Schema):
    detail: str
    request_id: str | None = None


class LivenessResponse(_Schema):
    status: Literal["ok"] = "ok"
    service: str
    version: str


class ReadinessResponse(_Schema):
    status: Literal["ready", "degraded"]
    version: str
    llm_reachable: bool
    llm_base_url: str
    configured_model: str
    model_available: bool
    database_ok: bool
    rag_enabled: bool


class AnalysisResponse(_Schema):
    analysis: str


class RequirementsResponse(_Schema):
    requirements: str


class ArtifactsSchema(_Schema):
    analysis: str
    requirements: str
    srs: str
    architecture: str
    tests: str

    @classmethod
    def from_domain(cls, artifacts: ProjectArtifacts) -> ArtifactsSchema:
        return cls(**{kind.value: text for kind, text in artifacts.items()})


class GenerationResponse(_Schema):
    project_id: int | None
    project_name: str
    artifacts: ArtifactsSchema


class ProjectSummaryResponse(_Schema):
    id: int
    project_name: str
    created_at: str

    @classmethod
    def from_domain(cls, summary: ProjectSummary) -> ProjectSummaryResponse:
        return cls(id=summary.id, project_name=summary.project_name, created_at=summary.created_at)


class ProjectDetailResponse(ProjectSummaryResponse):
    artifacts: ArtifactsSchema

    @classmethod
    def from_record(cls, record: ProjectRecord) -> ProjectDetailResponse:
        return cls(
            id=record.id,
            project_name=record.project_name,
            created_at=record.created_at,
            artifacts=ArtifactsSchema.from_domain(record.artifacts),
        )


class StatsResponse(_Schema):
    total_projects: int
    total_requirements: int
    total_srs_documents: int
    total_test_cases: int

    @classmethod
    def from_domain(cls, stats: DashboardStats) -> StatsResponse:
        return cls(
            total_projects=stats.total_projects,
            total_requirements=stats.total_requirements,
            total_srs_documents=stats.total_srs_documents,
            total_test_cases=stats.total_test_cases,
        )
