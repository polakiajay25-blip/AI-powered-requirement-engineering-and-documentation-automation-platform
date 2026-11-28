"""Retrieval-Augmented Generation: FAISS index builder and retriever."""

from docuai.rag.retriever import RAGRetriever
from docuai.rag.vector_store import VectorStoreBuilder, create_embeddings

__all__ = ["RAGRetriever", "VectorStoreBuilder", "create_embeddings"]
