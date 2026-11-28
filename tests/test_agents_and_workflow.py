"""LLM client resilience, agents, LangGraph workflow, and PipelineService."""

from __future__ import annotations

import httpx
import pytest

from docuai.agents import AnalystAgent, RequirementAgent
from docuai.config.settings import AgentPromptSpec, PromptsConfig
from docuai.core.exceptions import (
    ConfigurationError,
    LLMError,
    LLMTimeoutError,
    LLMUnavailableError,
    ValidationError,
)
from docuai.domain.models import StepStatus
from docuai.llm.client import LLMClient
from docuai.services.pipeline import PERSISTENCE_STEP
from tests.helpers import PROJECT_IDEA, FakeBackend, FakeContextProvider


class _NotFound(Exception):
    status_code = 404


# -- LLM client --------------------------------------------------------------------------
def test_llm_retries_transient_failures_with_exponential_backoff(settings) -> None:
    backend = FakeBackend(failures=[httpx.ConnectError("down"), httpx.ReadTimeout("slow")])
    delays: list[float] = []
    cfg = settings.llm.model_copy(update={"max_retries": 2, "retry_backoff_seconds": 1.0})
    client = LLMClient(cfg, backend=backend, sleep=delays.append)

    assert "Business Analysis" in client.invoke("Senior Business Analyst prompt")
    assert len(backend.calls) == 3
    assert delays == [1.0, 2.0]


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (httpx.ReadTimeout("slow"), LLMTimeoutError),
        (httpx.ConnectError("refused"), LLMUnavailableError),
    ],
)
def test_llm_raises_typed_error_after_exhausting_retries(settings, error, expected) -> None:
    backend = FakeBackend(failures=[error] * 10)
    client = LLMClient(settings.llm, backend=backend, sleep=lambda _s: None)
    with pytest.raises(expected):
        client.invoke("prompt")
    assert len(backend.calls) == settings.llm.max_retries + 1


def test_llm_does_not_retry_non_transient_errors(settings) -> None:
    backend = FakeBackend(failures=[_NotFound("model missing")])
    client = LLMClient(settings.llm, backend=backend, sleep=lambda _s: None)
    with pytest.raises(LLMError, match="ollama pull"):
        client.invoke("prompt")
    assert len(backend.calls) == 1


def test_llm_empty_response_is_an_error(settings) -> None:
    class Blank:
        def invoke(self, input: str) -> str:  # noqa: A002
            return "   "

    with pytest.raises(LLMError, match="empty"):
        LLMClient(settings.llm, backend=Blank()).invoke("prompt")


def test_health_check_reports_model_availability(settings, monkeypatch) -> None:
    def fake_get(url: str, timeout: float) -> httpx.Response:
        assert url.endswith("/api/tags")
        return httpx.Response(
            200,
            json={"models": [{"name": f"{settings.llm.model}:latest"}]},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", fake_get)
    health = LLMClient(settings.llm).check_health()
    assert health.reachable and health.configured_model_available


def test_health_check_handles_unreachable_server(settings, monkeypatch) -> None:
    def fake_get(url: str, timeout: float) -> httpx.Response:
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "get", fake_get)
    health = LLMClient(settings.llm).check_health()
    assert not health.reachable and health.error


# -- agents ------------------------------------------------------------------------------
def test_agent_rejects_template_with_wrong_placeholders(settings) -> None:
    bad = PromptsConfig(
        no_context_fallback="none",
        agents={"analyst": AgentPromptSpec(template="Analyse {idea}")},
    )
    with pytest.raises(ConfigurationError, match="placeholders"):
        AnalystAgent(bad, LLMClient(settings.llm, backend=FakeBackend()))


def test_agent_rejects_empty_input(settings, prompts) -> None:
    agent = AnalystAgent(prompts, LLMClient(settings.llm, backend=FakeBackend()))
    with pytest.raises(ValidationError):
        agent.run("   ")


def test_requirement_agent_uses_fallback_when_no_context(settings, prompts) -> None:
    backend = FakeBackend()
    agent = RequirementAgent(
        prompts, LLMClient(settings.llm, backend=backend), FakeContextProvider(context="")
    )
    agent.run(PROJECT_IDEA)
    assert prompts.no_context_fallback.strip() in backend.calls[0]


def test_user_braces_are_not_interpreted_as_placeholders(settings, prompts) -> None:
    backend = FakeBackend()
    AnalystAgent(prompts, LLMClient(settings.llm, backend=backend)).run(
        "App with {weird} {0} input"
    )
    assert "{weird} {0}" in backend.calls[0]


# -- workflow & pipeline -----------------------------------------------------------------
def test_pipeline_runs_all_steps_in_order_and_persists(container, context_provider) -> None:
    events: list[tuple[str, StepStatus]] = []
    result = container.pipeline.generate_all(
        PROJECT_IDEA, on_step=lambda step, status: events.append((step, status))
    )

    assert result.project_id is not None
    assert "FR-01" in result.artifacts.requirements
    assert "FT-01" in result.artifacts.tests
    assert context_provider.queries == [PROJECT_IDEA]

    completed = [step for step, status in events if status is StepStatus.COMPLETED]
    assert tuple(completed) == container.pipeline.step_names
    assert completed[-1] == PERSISTENCE_STEP

    saved = container.repository.get_project(result.project_id)
    assert saved is not None and saved.artifacts == result.artifacts


def test_pipeline_without_persistence(container) -> None:
    result = container.pipeline.generate_all(PROJECT_IDEA, persist=False)
    assert result.project_id is None
    assert container.repository.get_stats().total_projects == 0


def test_pipeline_validation_failure_runs_no_agents(container, backend) -> None:
    with pytest.raises(ValidationError):
        container.pipeline.generate_all("tell me about yourself")
    assert backend.calls == []


def test_failed_step_propagates_and_persists_nothing(container, backend) -> None:
    backend.failures.extend([ValueError("boom")])
    with pytest.raises(LLMError):
        container.pipeline.generate_all(PROJECT_IDEA)
    assert container.repository.get_stats().total_projects == 0


def test_single_agent_endpoints(container) -> None:
    assert "Business Analysis" in container.pipeline.analyze(PROJECT_IDEA)
    assert "FR-01" in container.pipeline.generate_requirements(PROJECT_IDEA)
