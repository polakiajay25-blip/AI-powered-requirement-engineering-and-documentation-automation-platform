"""Composition root: builds and wires every service exactly once.

Entrypoints (API, UI, CLI) obtain dependencies from a :class:`ServiceContainer` instead
of constructing them ad hoc, so expensive resources (embedding model, FAISS index, HTTP
clients) are shared and tests can substitute any collaborator.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from docuai.agents import (
    AnalystAgent,
    ArchitectureAgent,
    ContextProvider,
    DocumentationAgent,
    QAAgent,
    RequirementAgent,
)
from docuai.config.settings import PromptsConfig, Settings, get_prompts, get_settings
from docuai.core.logging import configure_logging
from docuai.domain.models import ArtifactKind
from docuai.llm.client import LLMClient, TextGenerator
from docuai.orchestration.workflow import PROJECT_KEY, DocuAIWorkflow, WorkflowStep
from docuai.persistence.repository import ProjectRepository
from docuai.rag.retriever import RAGRetriever
from docuai.services.diagrams import DiagramBuilder
from docuai.services.exporter import ExportService
from docuai.services.pipeline import PipelineService


@dataclass(frozen=True)
class ServiceContainer:
    """Fully wired application services."""

    settings: Settings
    prompts: PromptsConfig
    llm: LLMClient
    retriever: RAGRetriever
    repository: ProjectRepository
    pipeline: PipelineService
    exporter: ExportService
    diagrams: DiagramBuilder


def build_container(
    settings: Settings,
    prompts: PromptsConfig,
    *,
    llm_backend: TextGenerator | None = None,
    context_provider: ContextProvider | None = None,
    retriever: RAGRetriever | None = None,
    repository: ProjectRepository | None = None,
) -> ServiceContainer:
    """Wire all services. Keyword overrides exist for testing and alternative backends."""
    llm = LLMClient(settings.llm, backend=llm_backend)
    rag = retriever or RAGRetriever(settings)
    repo = repository or ProjectRepository(
        settings.database, settings.resolve_path(settings.database.path)
    )

    analyst = AnalystAgent(prompts, llm)
    requirement = RequirementAgent(prompts, llm, context_provider or rag)
    workflow = DocuAIWorkflow(
        [
            WorkflowStep(analyst, PROJECT_KEY, ArtifactKind.ANALYSIS),
            WorkflowStep(requirement, PROJECT_KEY, ArtifactKind.REQUIREMENTS),
            WorkflowStep(
                DocumentationAgent(prompts, llm), ArtifactKind.REQUIREMENTS.value, ArtifactKind.SRS
            ),
            WorkflowStep(
                ArchitectureAgent(prompts, llm),
                ArtifactKind.REQUIREMENTS.value,
                ArtifactKind.ARCHITECTURE,
            ),
            WorkflowStep(
                QAAgent(prompts, llm), ArtifactKind.REQUIREMENTS.value, ArtifactKind.TESTS
            ),
        ]
    )
    pipeline = PipelineService(settings.validation, workflow, repo, analyst, requirement)

    return ServiceContainer(
        settings=settings,
        prompts=prompts,
        llm=llm,
        retriever=rag,
        repository=repo,
        pipeline=pipeline,
        exporter=ExportService(settings),
        diagrams=DiagramBuilder(settings.diagrams),
    )


@lru_cache(maxsize=1)
def get_container() -> ServiceContainer:
    """Process-wide container built from the cached settings (configures logging once)."""
    settings = get_settings()
    configure_logging(settings)
    return build_container(settings, get_prompts())
