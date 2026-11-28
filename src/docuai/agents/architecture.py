"""Solutions Architecture agent."""

from __future__ import annotations

from typing import ClassVar

from docuai.agents.base import RequirementsConsumerAgent


class ArchitectureAgent(RequirementsConsumerAgent):
    """Produces system architecture, database schema, and deployment design."""

    key: ClassVar[str] = "architecture"
