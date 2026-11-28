"""Saved project management and export endpoints."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Query, Response, status

from docuai.api.dependencies import ExporterDep, RepositoryDep, SettingsDep
from docuai.api.schemas import (
    ErrorResponse,
    ProjectDetailResponse,
    ProjectSummaryResponse,
    StatsResponse,
)
from docuai.core.exceptions import NotFoundError
from docuai.domain.models import ExportFormat, ProjectRecord
from docuai.persistence.repository import ProjectRepository

_NOT_FOUND: dict[int | str, dict[str, object]] = {
    status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Project not found"}
}

router = APIRouter(prefix="/projects", tags=["Projects"])


def _require(repo: ProjectRepository, project_id: int) -> ProjectRecord:
    record = repo.get_project(project_id)
    if record is None:
        raise NotFoundError(f"Project {project_id} not found.")
    return record


@router.get("", response_model=list[ProjectSummaryResponse])
def list_projects(
    repo: RepositoryDep,
    settings: SettingsDep,
    limit: Annotated[int | None, Query(ge=1, description="Page size")] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(max_length=200)] = None,
) -> list[ProjectSummaryResponse]:
    """List saved projects newest-first (paginated)."""
    page_size = min(limit or settings.api.default_page_size, settings.api.max_page_size)
    return [
        ProjectSummaryResponse.from_domain(p)
        for p in repo.list_projects(limit=page_size, offset=offset, search=search)
    ]


@router.get("/stats", response_model=StatsResponse)
def stats(repo: RepositoryDep) -> StatsResponse:
    """Aggregated platform metrics."""
    return StatsResponse.from_domain(repo.get_stats())


@router.get("/{project_id}", response_model=ProjectDetailResponse, responses=_NOT_FOUND)
def get_project(project_id: int, repo: RepositoryDep) -> ProjectDetailResponse:
    """Retrieve a full project by ID."""
    return ProjectDetailResponse.from_record(_require(repo, project_id))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_NOT_FOUND)
def delete_project(project_id: int, repo: RepositoryDep) -> Response:
    """Delete a saved project."""
    if not repo.delete_project(project_id):
        raise NotFoundError(f"Project {project_id} not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{project_id}/export/{fmt}", responses=_NOT_FOUND)
def export_project(
    project_id: int, fmt: ExportFormat, repo: RepositoryDep, exporter: ExporterDep
) -> Response:
    """Download a saved project as TXT, DOCX, or PDF."""
    record = _require(repo, project_id)
    document = exporter.export(fmt, record.project_name, record.artifacts, project_id=record.id)
    disposition = f"attachment; filename*=UTF-8''{quote(document.filename)}"
    return Response(
        content=document.content,
        media_type=document.media_type,
        headers={"Content-Disposition": disposition},
    )
