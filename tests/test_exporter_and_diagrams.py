"""Exports (TXT/DOCX/PDF) and Graphviz diagram builders."""

from __future__ import annotations

import pytest

from docuai.domain.models import ExportFormat, ProjectArtifacts
from docuai.services.diagrams import DiagramBuilder
from docuai.services.exporter import ExportService, slugify
from tests.helpers import REQUIREMENTS_OUTPUT

SPECIAL = ProjectArtifacts(
    requirements=(
        "# Overview\n- As a <user>, I want A & B -> C.\n### Details\nCheck x < 10 && y > 5."
    ),
)


@pytest.mark.parametrize(
    ("fmt", "magic"),
    [(ExportFormat.TXT, b"DocuAI"), (ExportFormat.DOCX, b"PK"), (ExportFormat.PDF, b"%PDF")],
)
def test_exports_handle_special_characters(settings, fmt: ExportFormat, magic: bytes) -> None:
    document = ExportService(settings).export(fmt, "Test <Project> & Co", SPECIAL, project_id=7)
    assert document.content.startswith(magic)
    assert document.filename == f"{settings.export.filename_prefix}_test-project-co_7.{fmt.value}"
    assert document.media_type


def test_txt_export_contains_all_sections(settings) -> None:
    text = ExportService(settings).to_txt("Name", SPECIAL).decode("utf-8")
    for title in settings.artifact_titles().values():
        assert title.upper() in text
    assert settings.export.empty_section_text in text


def test_slugify_is_ascii_and_bounded() -> None:
    assert slugify("Café Ordering — Système!") == "cafe-ordering-systeme"
    assert len(slugify("x" * 500)) <= 48
    assert slugify("!!!") == ""


def test_use_case_and_er_diagrams_reflect_content(settings) -> None:
    builder = DiagramBuilder(settings.diagrams)
    use_case = builder.use_case(REQUIREMENTS_OUTPUT, "Inventory")
    er = builder.entity_relationship(REQUIREMENTS_OUTPUT, "")

    assert "Warehouse Manager" in use_case
    assert "FR-01: Track real-time stock levels" in use_case
    assert "PurchaseOrder" in er
    assert settings.diagrams.theme.background in use_case


def test_diagrams_fall_back_and_escape_labels(settings) -> None:
    builder = DiagramBuilder(settings.diagrams)
    use_case = builder.use_case("", 'Evil "quoted" \\ name')
    assert '\\"quoted\\"' in use_case
    assert settings.diagrams.fallback_actors[0] in use_case
    er = builder.entity_relationship("", "")
    assert settings.diagrams.fallback_entities[0] in er
    assert builder.platform_architecture("X").startswith("digraph {")
