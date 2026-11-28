"""Process-wide cached resources for the Streamlit app."""

from __future__ import annotations

import threading
import time

import streamlit as st

from docuai.container import ServiceContainer, get_container
from docuai.domain.models import ExportFormat, ProjectArtifacts
from docuai.llm.client import LLMHealth
from docuai.services.exporter import ExportedDocument, ExportService


@st.cache_resource(show_spinner=False)
def container() -> ServiceContainer:
    """Shared services (LLM client, retriever, repository) across all sessions."""
    return get_container()


_health_lock = threading.Lock()
_health_cache: tuple[float, LLMHealth] | None = None


def llm_health(services: ServiceContainer, force: bool = False) -> LLMHealth:
    """LLM health with a configurable TTL so reruns don't block on network probes."""
    global _health_cache
    ttl = services.settings.ui.health_cache_ttl_seconds
    now = time.monotonic()
    with _health_lock:
        if not force and _health_cache is not None and now - _health_cache[0] < ttl:
            return _health_cache[1]
    health = services.llm.check_health()
    with _health_lock:
        _health_cache = (time.monotonic(), health)
    return health


@st.cache_data(show_spinner=False, max_entries=64)
def export_document(
    _exporter: ExportService,
    fmt: ExportFormat,
    project_name: str,
    artifacts: ProjectArtifacts,
    project_id: int | None,
) -> ExportedDocument:
    """Memoized export rendering keyed by content (exporter excluded from the hash)."""
    return _exporter.export(fmt, project_name, artifacts, project_id=project_id)
