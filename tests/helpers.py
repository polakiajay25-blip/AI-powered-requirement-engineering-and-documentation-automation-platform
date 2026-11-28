"""Test doubles and helpers shared across the suite."""

from __future__ import annotations

from pathlib import Path

from docuai.config.settings import Settings

PROJECT_IDEA = "Build an AI warehouse inventory management platform"

REQUIREMENTS_OUTPUT = (
    "2. SYSTEM ACTORS\n- Warehouse Manager\n- Supplier\n"
    "3. FUNCTIONAL REQUIREMENTS\n"
    "FR-01: Track real-time stock levels\n"
    "FR-02: Trigger automated reorder alerts\n"
    "5. USER STORIES\n"
    "US-01: As a <manager>, I want alerts & reports -> faster restocking.\n"
    "10. DATA REQUIREMENTS\n- Product\n- Warehouse\n- PurchaseOrder"
)
TESTS_OUTPUT = (
    "| Test Case ID | Test Type | Scenario |\n|---|---|---|\n"
    "| FT-01 | Functional | Add stock |\n"
    "| IT-01 | Integration | API |\n"
    "| AT-01 | Acceptance | E2E |"
)


class FakeBackend:
    """Deterministic LLM backend keyed on the persona each prompt template declares."""

    def __init__(self, failures: list[Exception] | None = None) -> None:
        self.calls: list[str] = []
        self.failures = list(failures or [])

    def invoke(self, input: str) -> str:  # noqa: A002 - LangChain signature
        self.calls.append(input)
        if self.failures:
            raise self.failures.pop(0)
        if "Business Analyst" in input:
            return "# Business Analysis\n1. Project Overview: Smart Inventory Platform"
        if "Requirement Engineer" in input:
            return REQUIREMENTS_OUTPUT
        if "Software Requirement Specification" in input:
            return "# 1. Introduction\n- Purpose: Inventory control"
        if "Solutions Architect" in input:
            return "# Architecture\nFastAPI + SQLite + FAISS"
        if "Quality Assurance" in input:
            return TESTS_OUTPUT
        return "Generated output"


class FakeContextProvider:
    """In-memory stand-in for the RAG retriever."""

    def __init__(self, context: str = "Sample SRS reference context") -> None:
        self.context = context
        self.queries: list[str] = []

    def get_context(self, query: str) -> str:
        self.queries.append(query)
        return self.context


def isolate(settings: Settings, tmp_path: Path) -> Settings:
    """Copy settings with every writable path redirected into ``tmp_path``."""
    return settings.model_copy(
        update={
            "database": settings.database.model_copy(
                update={"path": str(tmp_path / "projects.db"), "journal_mode": "DELETE"}
            ),
            "logging": settings.logging.model_copy(update={"file_path": ""}),
            "rag": settings.rag.model_copy(
                update={
                    "enabled": False,
                    "documents_dir": str(tmp_path / "documents"),
                    "vector_store_dir": str(tmp_path / "faiss"),
                }
            ),
            "llm": settings.llm.model_copy(update={"retry_backoff_seconds": 0.0}),
        }
    )
