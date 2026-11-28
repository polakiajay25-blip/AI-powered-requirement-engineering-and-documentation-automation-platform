"""Business Analyst agent."""

from __future__ import annotations

from typing import ClassVar

from docuai.agents.base import BaseAgent


class AnalystAgent(BaseAgent):
    """Produces a structured business analysis report from a project idea."""

    key: ClassVar[str] = "analyst"
    variables: ClassVar[frozenset[str]] = frozenset({"project_idea"})

    def build_variables(self, text: str) -> dict[str, str]:
        return {"project_idea": text}
