"""Software Requirements Specification (SRS) documentation agent."""

from __future__ import annotations

from typing import ClassVar

from docuai.agents.base import RequirementsConsumerAgent


class DocumentationAgent(RequirementsConsumerAgent):
    """Produces IEEE-aligned SRS documentation from a requirements specification."""

    key: ClassVar[str] = "documentation"
