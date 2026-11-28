"""Application service: validation → agent workflow → persistence."""

from __future__ import annotations

from docuai.agents.analyst import AnalystAgent
from docuai.agents.requirement import RequirementAgent
from docuai.config.settings import ValidationSettings
from docuai.core.logging import get_logger
from docuai.core.validation import require_valid_project
from docuai.domain.models import PipelineResult, StepStatus
from docuai.orchestration.workflow import DocuAIWorkflow, ProgressCallback
from docuai.persistence.repository import ProjectRepository

logger = get_logger(__name__)

PERSISTENCE_STEP = "persistence"


class PipelineService:
    """Single entry point used by the API, UI, and CLI to generate documentation."""

    def __init__(
        self,
        validation: ValidationSettings,
        workflow: DocuAIWorkflow,
        repository: ProjectRepository,
        analyst: AnalystAgent,
        requirement: RequirementAgent,
    ) -> None:
        self._validation = validation
        self._workflow = workflow
        self._repository = repository
        self._analyst = analyst
        self._requirement = requirement

    @property
    def step_names(self) -> tuple[str, ...]:
        """Ordered progress step identifiers emitted by :meth:`generate_all`."""
        return (*self._workflow.step_names, PERSISTENCE_STEP)

    def validate(self, project_idea: object) -> str:
        """Return the normalized idea or raise :class:`~docuai.core.exceptions.ValidationError`."""
        return require_valid_project(project_idea, self._validation)

    def analyze(self, project_idea: str) -> str:
        """Run only the business analyst agent."""
        return self._analyst.run(self.validate(project_idea))

    def generate_requirements(self, project_idea: str) -> str:
        """Run only the RAG-augmented requirement agent."""
        return self._requirement.run(self.validate(project_idea))

    def generate_all(
        self,
        project_idea: str,
        persist: bool = True,
        on_step: ProgressCallback | None = None,
    ) -> PipelineResult:
        """Run every agent and optionally persist the result.

        Errors from any step propagate unchanged; nothing is persisted for a failed run.
        """
        normalized = self.validate(project_idea)
        artifacts = self._workflow.run(normalized, on_step=on_step)

        project_id: int | None = None
        if persist:
            if on_step:
                on_step(PERSISTENCE_STEP, StepStatus.RUNNING)
            project_id = self._repository.save_project(normalized, artifacts)
            if on_step:
                on_step(PERSISTENCE_STEP, StepStatus.COMPLETED)
            logger.info("Persisted generated project id=%d", project_id)

        return PipelineResult(project_id=project_id, project_name=normalized, artifacts=artifacts)
