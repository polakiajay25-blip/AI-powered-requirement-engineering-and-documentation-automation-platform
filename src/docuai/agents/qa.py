"""Quality Assurance test-case generation agent."""

from __future__ import annotations

from typing import ClassVar

from docuai.agents.base import RequirementsConsumerAgent


class QAAgent(RequirementsConsumerAgent):
    """Produces functional, integration, and acceptance test cases."""

    key: ClassVar[str] = "qa"
