"""FAISS index build, staleness detection, and graceful degradation (fake embeddings)."""

from __future__ import annotations

from pathlib import Path

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding

from docuai.rag.retriever import RAGRetriever
from docuai.rag.vector_store import MANIFEST_FILE, VectorStoreBuilder


@pytest.fixture
def rag_settings(settings, tmp_path: Path):
    docs = tmp_path / "documents"
    docs.mkdir()
    (docs / "banking.txt").write_text(
        "Banking SRS: accounts, transfers, MFA security.", encoding="utf-8"
    )
    (docs / "ignored.bin").write_bytes(b"\x00\x01")
    return settings.model_copy(
        update={"rag": settings.rag.model_copy(update={"enabled": True, "top_k": 1})}
    )


def _builder(settings) -> VectorStoreBuilder:
    return VectorStoreBuilder(settings, embeddings=DeterministicFakeEmbedding(size=16))


def test_build_writes_index_and_manifest(rag_settings) -> None:
    builder = _builder(rag_settings)
    assert [p.name for p in builder.source_files()] == ["banking.txt"]
    assert not builder.is_index_current()

    assert builder.build() >= 1
    assert (builder.store_dir / MANIFEST_FILE).is_file()
    assert builder.is_index_current()


def test_index_becomes_stale_when_documents_change(rag_settings, tmp_path: Path) -> None:
    builder = _builder(rag_settings)
    builder.build()
    (tmp_path / "documents" / "new.md").write_text("Hospital SRS", encoding="utf-8")
    assert not builder.is_index_current()


def test_retriever_auto_builds_and_returns_context(rag_settings) -> None:
    retriever = RAGRetriever(rag_settings, builder=_builder(rag_settings))
    assert "Banking SRS" in retriever.get_context("bank transfers")
    assert retriever.get_context("   ") == ""


def test_retriever_disabled_returns_empty(settings) -> None:
    retriever = RAGRetriever(settings, builder=_builder(settings))
    assert not retriever.warm_up()
    assert retriever.get_context("anything") == ""


def test_retriever_with_no_documents_degrades_gracefully(settings) -> None:
    enabled = settings.model_copy(update={"rag": settings.rag.model_copy(update={"enabled": True})})
    retriever = RAGRetriever(enabled, builder=_builder(enabled))
    assert retriever.get_context("query") == ""
