"""Templates, Analytics, Settings, and Help pages."""

from __future__ import annotations

import streamlit as st

from docuai.container import ServiceContainer
from docuai.core.exceptions import DocuAIError
from docuai.llm.client import LLMHealth
from docuai.ui import components, resources, state


def _use_template(description: str, target_page: str) -> None:
    state.set_idea_draft(description)
    state.navigate(target_page)


def render_templates(services: ServiceContainer, _health: LLMHealth) -> None:
    settings = services.settings
    st.title("🗂️ Project Templates")
    st.write("Pick a starter template to pre-fill the generator.")
    home = settings.ui.navigation[0].id
    for idx, template in enumerate(settings.ui.templates):
        with st.container(border=True):
            st.subheader(f"{template.name} · `{template.category}`")
            st.write(template.description)
            st.button(
                "Use Template",
                key=f"tpl_{idx}",
                on_click=_use_template,
                args=(template.description, home),
            )


def render_analytics(services: ServiceContainer, _health: LLMHealth) -> None:
    settings, repo = services.settings, services.repository
    st.title("📊 Platform Analytics")
    stats = repo.get_stats()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Projects", stats.total_projects)
    c2.metric("Functional Requirements", stats.total_requirements)
    c3.metric("SRS Documents", stats.total_srs_documents)
    c4.metric("Test Cases", stats.total_test_cases)

    recent = repo.list_projects(limit=settings.ui.recent_projects_limit)
    if recent:
        st.subheader("Recent Generations")
        st.dataframe(
            [
                {
                    "ID": p.id,
                    "Project": components.short_title(p.project_name, settings.ui.title_max_length),
                    "Created At": p.created_at,
                }
                for p in recent
            ],
            width="stretch",
            hide_index=True,
        )


def render_settings(services: ServiceContainer, _health: LLMHealth) -> None:
    settings = services.settings
    st.title("⚙️ Runtime Settings & Health")
    if st.button("🔄 Refresh health"):
        resources.llm_health(services, force=True)
    health = resources.llm_health(services)

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("LLM Runtime")
        st.json(
            {
                "provider": settings.llm.provider,
                "model": settings.llm.model,
                "base_url": settings.llm.base_url,
                "reachable": health.reachable,
                "model_available": health.configured_model_available,
                "available_models": health.available_models,
                "timeout_seconds": settings.llm.timeout_seconds,
                "max_retries": settings.llm.max_retries,
            }
        )
        if health.error:
            st.warning(f"LLM connection note: {health.error}")
        elif health.reachable and not health.configured_model_available:
            st.warning(
                f"Model '{settings.llm.model}' is not pulled. "
                f"Run `ollama pull {settings.llm.model}`."
            )

    with col2:
        st.subheader("RAG & Persistence")
        st.json(
            {
                "rag_enabled": settings.rag.enabled,
                "documents_dir": str(settings.resolve_path(settings.rag.documents_dir)),
                "vector_store_dir": str(settings.resolve_path(settings.rag.vector_store_dir)),
                "embedding_model": settings.rag.embedding_model,
                "database_path": str(services.repository.db_path),
            }
        )
        if st.button("🔄 Rebuild FAISS Vector Index", disabled=not settings.rag.enabled):
            with st.spinner("Indexing reference documents..."):
                try:
                    chunks = services.retriever.rebuild_index()
                except DocuAIError as exc:
                    st.error(str(exc))
                else:
                    st.success(f"Vector index rebuilt with {chunks} chunks.")


def render_help(services: ServiceContainer, _health: LLMHealth) -> None:
    st.title("❓ Help & Support")
    for topic in services.settings.ui.help_topics:
        with st.container(border=True):
            st.subheader(topic.title)
            st.markdown(topic.body)
