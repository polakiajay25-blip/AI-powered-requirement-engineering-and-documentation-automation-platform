"""Base agent rendering externally configured prompt templates through the LLM client."""

from __future__ import annotations

import string
from abc import ABC, abstractmethod
from typing import ClassVar

from docuai.config.settings import PromptsConfig
from docuai.core.exceptions import ConfigurationError, ValidationError
from docuai.core.logging import get_logger
from docuai.llm.client import LLMClient

logger = get_logger(__name__)


def _template_fields(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


class BaseAgent(ABC):
    """Shared foundation for all domain agents.

    Subclasses declare a ``key`` (matching ``prompts.yaml``), the template variables they
    supply via ``variables``, and implement :meth:`build_variables`.
    """

    key: ClassVar[str]
    variables: ClassVar[frozenset[str]]

    def __init__(self, prompts: PromptsConfig, llm: LLMClient) -> None:
        spec = prompts.agents.get(self.key)
        if spec is None:
            raise ConfigurationError(f"prompts.yaml has no template for agent '{self.key}'.")
        fields = _template_fields(spec.template)
        if fields != self.variables:
            raise ConfigurationError(
                f"Prompt template for agent '{self.key}' must use exactly the placeholders "
                f"{sorted(self.variables)}; found {sorted(fields)}."
            )
        self._template = spec.template
        self._llm = llm

    @abstractmethod
    def build_variables(self, text: str) -> dict[str, str]:
        """Map the agent's input text to template variables."""

    def run(self, text: str) -> str:
        """Render the prompt for ``text`` and return the generated document."""
        if not isinstance(text, str) or not text.strip():
            raise ValidationError(f"The {self.key} agent requires non-empty input.")
        prompt = self._template.format(**self.build_variables(text.strip()))
        logger.info("Running agent=%s prompt_chars=%d", self.key, len(prompt))
        return self._llm.invoke(prompt)


class RequirementsConsumerAgent(BaseAgent):
    """Agent whose only input is the generated requirements specification."""

    variables: ClassVar[frozenset[str]] = frozenset({"requirements"})

    def build_variables(self, text: str) -> dict[str, str]:
        return {"requirements": text}
