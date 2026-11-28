"""FastAPI dependency providers resolving services from the app's container."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from docuai.config.settings import Settings
from docuai.container import ServiceContainer
from docuai.llm.client import LLMClient
from docuai.persistence.repository import ProjectRepository
from docuai.services.exporter import ExportService
from docuai.services.pipeline import PipelineService


def get_container(request: Request) -> ServiceContainer:
    container: ServiceContainer = request.app.state.container
    return container


ContainerDep = Annotated[ServiceContainer, Depends(get_container)]


def get_settings_dep(container: ContainerDep) -> Settings:
    return container.settings


def get_pipeline(container: ContainerDep) -> PipelineService:
    return container.pipeline


def get_repository(container: ContainerDep) -> ProjectRepository:
    return container.repository


def get_exporter(container: ContainerDep) -> ExportService:
    return container.exporter


def get_llm(container: ContainerDep) -> LLMClient:
    return container.llm


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
PipelineDep = Annotated[PipelineService, Depends(get_pipeline)]
RepositoryDep = Annotated[ProjectRepository, Depends(get_repository)]
ExporterDep = Annotated[ExportService, Depends(get_exporter)]
LLMDep = Annotated[LLMClient, Depends(get_llm)]
