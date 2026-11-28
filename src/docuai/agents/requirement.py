"""Requirement Engineering agent augmented with retrieved reference context."""

from __future__ import annotations

from typing import ClassVar, Protocol

from docuai.agents.base import BaseAgent
from docuai.config.settings import PromptsConfig
from docuai.llm.client import LLMClient


class ContextProvider(Protocol):
    """Anything that can supply reference context for a query (e.g. the RAG retriever)."""

    def get_context(self, query: str) -> str: ...


class RequirementAgent(BaseAgent):
    """Produces functional/non-functional requirements, user stories, and modules."""

    key: ClassVar[str] = "requirement"
    variables: ClassVar[frozenset[str]] = frozenset({"project_idea", "context"})

    def __init__(
        self, prompts: PromptsConfig, llm: LLMClient, context_provider: ContextProvider
    ) -> None:
        super().__init__(prompts, llm)
        self._context_provider = context_provider
        self._no_context_fallback = prompts.no_context_fallback.strip()

    def build_variables(self, text: str) -> dict[str, str]:
        context = self._context_provider.get_context(text).strip()
        return {"project_idea": text, "context": context or self._no_context_fallback}
