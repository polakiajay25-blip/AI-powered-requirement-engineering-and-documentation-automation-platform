"""FAISS vector-store builder for TXT, Markdown, and PDF reference documents.

Each index is saved with a ``manifest.json`` fingerprint of the source documents and
indexing parameters, so stale indexes can be detected and rebuilt automatically.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from docuai.config.settings import RAGSettings, Settings
from docuai.core.exceptions import RAGError
from docuai.core.logging import get_logger

logger = get_logger(__name__)

INDEX_FILE = "index.faiss"
MANIFEST_FILE = "manifest.json"
_PDF_SUFFIX = ".pdf"
_HASH_CHUNK_BYTES = 1 << 16


def create_embeddings(model_name: str) -> Any:
    """Create HuggingFace sentence-transformer embeddings (imported lazily; heavy deps)."""
    from langchain_huggingface import HuggingFaceEmbeddings

    return HuggingFaceEmbeddings(model_name=model_name)


class VectorStoreBuilder:
    """Loads reference documents, chunks them, and persists a FAISS index."""

    def __init__(self, settings: Settings, embeddings: Any | None = None) -> None:
        self._cfg: RAGSettings = settings.rag
        self._docs_dir = settings.resolve_path(self._cfg.documents_dir)
        self._store_dir = settings.resolve_path(self._cfg.vector_store_dir)
        self._embeddings = embeddings

    @property
    def store_dir(self) -> Path:
        return self._store_dir

    def embeddings(self) -> Any:
        if self._embeddings is None:
            logger.info("Loading embedding model %s", self._cfg.embedding_model)
            self._embeddings = create_embeddings(self._cfg.embedding_model)
        return self._embeddings

    # -- source discovery -------------------------------------------------------------
    def source_files(self) -> list[Path]:
        """Supported document files under the documents directory, sorted for determinism."""
        if not self._docs_dir.is_dir():
            logger.warning("Documents directory does not exist: %s", self._docs_dir)
            return []
        allowed = set(self._cfg.supported_extensions)
        return sorted(
            p for p in self._docs_dir.rglob("*") if p.is_file() and p.suffix.lower() in allowed
        )

    def fingerprint(self) -> str:
        """Hash of document contents and indexing parameters."""
        digest = hashlib.sha256()
        params = {
            "embedding_model": self._cfg.embedding_model,
            "chunk_size": self._cfg.chunk_size,
            "chunk_overlap": self._cfg.chunk_overlap,
        }
        digest.update(json.dumps(params, sort_keys=True).encode("utf-8"))
        for path in self.source_files():
            digest.update(path.relative_to(self._docs_dir).as_posix().encode("utf-8"))
            with path.open("rb") as handle:
                for block in iter(lambda: handle.read(_HASH_CHUNK_BYTES), b""):
                    digest.update(block)
        return digest.hexdigest()

    def is_index_current(self) -> bool:
        """True when a saved index exists and matches the current documents/parameters."""
        manifest = self._store_dir / MANIFEST_FILE
        if not (self._store_dir / INDEX_FILE).is_file() or not manifest.is_file():
            return False
        try:
            saved = json.loads(manifest.read_text(encoding="utf-8")).get("fingerprint")
        except (OSError, ValueError):
            return False
        return bool(saved) and saved == self.fingerprint()

    def load_documents(self) -> list[Document]:
        """Load every supported, readable document."""
        loaded: list[Document] = []
        for path in self.source_files():
            try:
                loaded.extend(self._load_file(path))
            except Exception as exc:  # noqa: BLE001 - one bad file must not abort indexing
                logger.warning("Skipping unreadable document %s: %s", path, exc)
        logger.info("Loaded %d document sections from %s", len(loaded), self._docs_dir)
        return loaded

    @staticmethod
    def _load_file(path: Path) -> list[Document]:
        if path.suffix.lower() == _PDF_SUFFIX:
            from pypdf import PdfReader

            docs = []
            for idx, page in enumerate(PdfReader(str(path)).pages, start=1):
                text = (page.extract_text() or "").strip()
                if text:
                    docs.append(
                        Document(page_content=text, metadata={"source": str(path), "page": idx})
                    )
            return docs
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        return [Document(page_content=text, metadata={"source": str(path)})] if text else []

    # -- build ------------------------------------------------------------------------
    def build(self) -> int:
        """Chunk, embed, and atomically persist the index. Returns the chunk count."""
        from langchain_community.vectorstores import FAISS
        from langchain_text_splitters import RecursiveCharacterTextSplitter

        fingerprint = self.fingerprint()
        documents = self.load_documents()
        if not documents:
            logger.warning("No documents available; FAISS index not built.")
            return 0

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self._cfg.chunk_size, chunk_overlap=self._cfg.chunk_overlap
        )
        chunks = splitter.split_documents(documents)
        if not chunks:
            return 0

        try:
            store = FAISS.from_documents(chunks, self.embeddings())
            self._store_dir.parent.mkdir(parents=True, exist_ok=True)
            staging = Path(tempfile.mkdtemp(prefix=".faiss-", dir=self._store_dir.parent))
            try:
                store.save_local(str(staging))
                (staging / MANIFEST_FILE).write_text(
                    json.dumps({"fingerprint": fingerprint, "chunks": len(chunks)}, indent=2),
                    encoding="utf-8",
                )
                if self._store_dir.exists():
                    shutil.rmtree(self._store_dir)
                staging.replace(self._store_dir)
            finally:
                shutil.rmtree(staging, ignore_errors=True)
        except Exception as exc:
            raise RAGError(f"Failed to build FAISS vector store: {exc}") from exc

        logger.info("Saved FAISS index (%d chunks) to %s", len(chunks), self._store_dir)
        return len(chunks)
