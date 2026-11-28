"""LangGraph workflow coordinating the documentation agents.

The graph is built from a single ordered step registry, so adding an agent means adding
one :class:`WorkflowStep`. Persistence is intentionally *not* part of the graph; it is an
application concern handled by :class:`docuai.services.pipeline.PipelineService`.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, TypedDict, cast

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from docuai.agents.base import BaseAgent
from docuai.core.logging import get_logger
from docuai.domain.models import ArtifactKind, ProjectArtifacts, StepStatus

logger = get_logger(__name__)

ProgressCallback = Callable[[str, StepStatus], None]
_CALLBACK_KEY = "on_step"
PROJECT_KEY = "project"


class ProjectState(TypedDict, total=False):
    """State passed between graph nodes; artifact keys mirror :class:`ArtifactKind`."""

    project: str
    analysis: str
    requirements: str
    srs: str
    architecture: str
    tests: str


@dataclass(frozen=True)
class WorkflowStep:
    """One agent invocation: reads ``source`` from state and writes ``output``."""

    agent: BaseAgent
    source: str
    output: ArtifactKind

    @property
    def name(self) -> str:
        return self.agent.key


def _noop(_step: str, _status: StepStatus) -> None:
    return None


class DocuAIWorkflow:
    """Compiles and executes the sequential multi-agent documentation graph."""

    def __init__(self, steps: Sequence[WorkflowStep]) -> None:
        if not steps:
            raise ValueError("Workflow requires at least one step.")
        names = [s.name for s in steps]
        if len(names) != len(set(names)):
            raise ValueError(f"Workflow step names must be unique: {names}")
        self._steps = tuple(steps)
        self._graph = self._compile()

    @property
    def step_names(self) -> tuple[str, ...]:
        return tuple(s.name for s in self._steps)

    def _make_node(self, step: WorkflowStep) -> Callable[[ProjectState, RunnableConfig], Any]:
        def node(state: ProjectState, config: RunnableConfig) -> dict[str, str]:
            notify = cast(
                ProgressCallback,
                (config.get("configurable") or {}).get(_CALLBACK_KEY, _noop),
            )
            notify(step.name, StepStatus.RUNNING)
            logger.info("Workflow step started: %s", step.name)
            source_text = cast(dict[str, str], state).get(step.source, "")
            output = step.agent.run(source_text)
            logger.info("Workflow step completed: %s (%d chars)", step.name, len(output))
            notify(step.name, StepStatus.COMPLETED)
            return {step.output.value: output}

        return node

    def _compile(self) -> Any:
        graph = StateGraph(ProjectState)
        previous = START
        for step in self._steps:
            graph.add_node(step.name, self._make_node(step))  # type: ignore[call-overload]
            graph.add_edge(previous, step.name)
            previous = step.name
        graph.add_edge(previous, END)
        return graph.compile()

    def run(self, project_idea: str, on_step: ProgressCallback | None = None) -> ProjectArtifacts:
        """Execute every step for an already-validated project idea."""
        config: RunnableConfig = {"configurable": {_CALLBACK_KEY: on_step or _noop}}
        final_state = self._graph.invoke({PROJECT_KEY: project_idea}, config=config)
        return ProjectArtifacts.from_mapping(dict(final_state))
