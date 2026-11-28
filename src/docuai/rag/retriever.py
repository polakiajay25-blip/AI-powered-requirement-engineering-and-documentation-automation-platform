"""Lazy, fault-tolerant FAISS retriever with automatic (re)indexing."""

from __future__ import annotations

import threading
from typing import Any

from docuai.config.settings import Settings
from docuai.core.logging import get_logger
from docuai.rag.vector_store import INDEX_FILE, VectorStoreBuilder

logger = get_logger(__name__)


class RAGRetriever:
    """Retrieves reference context; degrades to an empty context rather than failing.

    The index is loaded once per process. When ``rag.auto_build_index`` is enabled, a
    missing or stale index (documents or parameters changed) is rebuilt on first use.
    """

    def __init__(self, settings: Settings, builder: VectorStoreBuilder | None = None) -> None:
        self._cfg = settings.rag
        self._builder = builder or VectorStoreBuilder(settings)
        self._retriever: Any | None = None
        self._initialized = False
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self._cfg.enabled

    def _load(self) -> Any | None:
        if not self._cfg.enabled:
            logger.info("RAG disabled by configuration.")
            return None

        from langchain_community.vectorstores import FAISS

        if not self._builder.is_index_current():
            if not self._cfg.auto_build_index:
                logger.warning(
                    "FAISS index at %s is missing or stale and auto_build_index is disabled.",
                    self._builder.store_dir,
                )
                if not (self._builder.store_dir / INDEX_FILE).is_file():
                    return None
            else:
                logger.info("FAISS index missing or stale; rebuilding.")
                if self._builder.build() == 0:
                    return None

        store = FAISS.load_local(
            str(self._builder.store_dir),
            self._builder.embeddings(),
            allow_dangerous_deserialization=self._cfg.allow_dangerous_deserialization,
        )
        logger.info("RAG retriever loaded from %s", self._builder.store_dir)
        return store.as_retriever(search_kwargs={"k": self._cfg.top_k})

    def _ensure_initialized(self) -> Any | None:
        if self._initialized:
            return self._retriever
        with self._lock:
            if not self._initialized:
                try:
                    self._retriever = self._load()
                except Exception as exc:  # noqa: BLE001 - RAG is an optional enhancement
                    logger.warning("RAG unavailable; continuing without context: %s", exc)
                    self._retriever = None
                self._initialized = True
        return self._retriever

    def warm_up(self) -> bool:
        """Eagerly load (or build) the index. Returns True when retrieval is available."""
        return self._ensure_initialized() is not None

    def rebuild_index(self) -> int:
        """Force a rebuild and reload on next query. Returns the number of chunks indexed."""
        with self._lock:
            chunks = self._builder.build()
            self._retriever = None
            self._initialized = False
        return chunks

    def get_context(self, query: str) -> str:
        """Return concatenated relevant chunks for ``query``, or ``''`` when unavailable."""
        if not query.strip():
            return ""
        retriever = self._ensure_initialized()
        if retriever is None:
            return ""
        try:
            docs = retriever.invoke(query)
        except Exception as exc:  # noqa: BLE001 - degrade gracefully
            logger.warning("RAG query failed; continuing without context: %s", exc)
            return ""
        return "\n\n".join(d.page_content for d in docs if getattr(d, "page_content", ""))
