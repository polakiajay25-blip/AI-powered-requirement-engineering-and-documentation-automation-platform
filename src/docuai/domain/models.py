"""Framework-agnostic domain models shared by every layer of the platform.

This module must not import from any other ``docuai`` package so it can sit at the
bottom of the dependency graph.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from enum import Enum


class ArtifactKind(str, Enum):
    """Every document produced by the generation pipeline, in canonical display order."""

    ANALYSIS = "analysis"
    REQUIREMENTS = "requirements"
    SRS = "srs"
    ARCHITECTURE = "architecture"
    TESTS = "tests"


class ExportFormat(str, Enum):
    """Supported download formats for generated documentation."""

    TXT = "txt"
    DOCX = "docx"
    PDF = "pdf"


class StepStatus(str, Enum):
    """Lifecycle states reported by pipeline progress callbacks."""

    RUNNING = "running"
    COMPLETED = "completed"


@dataclass(frozen=True)
class ProjectArtifacts:
    """The full set of generated documents for one project."""

    analysis: str = ""
    requirements: str = ""
    srs: str = ""
    architecture: str = ""
    tests: str = ""

    def get(self, kind: ArtifactKind) -> str:
        """Return the document text for a given artifact kind."""
        return str(getattr(self, kind.value))

    def items(self) -> list[tuple[ArtifactKind, str]]:
        """Return (kind, text) pairs in canonical order."""
        return [(kind, self.get(kind)) for kind in ArtifactKind]

    def is_empty(self) -> bool:
        """True when no artifact contains any non-whitespace content."""
        return not any(text.strip() for _, text in self.items())

    @classmethod
    def from_mapping(cls, data: dict[str, object]) -> ProjectArtifacts:
        """Build artifacts from a mapping, ignoring unknown keys and coercing ``None`` to ``''``."""
        names = {f.name for f in fields(cls)}
        return cls(**{k: str(v or "") for k, v in data.items() if k in names})


@dataclass(frozen=True)
class ProjectRecord:
    """A persisted generation run."""

    id: int
    project_name: str
    created_at: str
    artifacts: ProjectArtifacts = field(default_factory=ProjectArtifacts)


@dataclass(frozen=True)
class ProjectSummary:
    """Lightweight listing row that avoids loading full document bodies."""

    id: int
    project_name: str
    created_at: str


@dataclass(frozen=True)
class DashboardStats:
    """Aggregated metrics derived from persisted projects."""

    total_projects: int
    total_requirements: int
    total_srs_documents: int
    total_test_cases: int


@dataclass(frozen=True)
class PipelineResult:
    """Outcome of a full generation run."""

    project_id: int | None
    project_name: str
    artifacts: ProjectArtifacts
