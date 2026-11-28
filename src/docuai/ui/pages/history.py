"""Project history: search, inspect, export, and delete saved projects."""

from __future__ import annotations

import streamlit as st

from docuai.container import ServiceContainer
from docuai.llm.client import LLMHealth
from docuai.ui import components


def render(services: ServiceContainer, _health: LLMHealth) -> None:
    settings, repo = services.settings, services.repository
    st.title("📚 Project History")

    query = st.text_input("Filter projects by name", placeholder="Type a keyword...")
    projects = repo.list_projects(limit=settings.ui.history_page_size, search=query or None)
    if not projects:
        st.info("No matching projects. Generate one from the Dashboard to see it here.")
        return

    title_len = settings.ui.title_max_length
    options = {
        p.id: f"#{p.id} · {components.short_title(p.project_name, title_len)} ({p.created_at})"
        for p in projects
    }
    selected_id = st.selectbox(
        f"Select a project (showing {len(projects)} most recent matches)",
        options=list(options),
        format_func=options.__getitem__,
    )
    record = repo.get_project(int(selected_id)) if selected_id is not None else None
    if record is None:
        st.warning("The selected project no longer exists.")
        return

    with st.expander("Original project idea", expanded=False):
        st.write(record.project_name)

    for kind, text in record.artifacts.items():
        display = settings.artifacts[kind]
        with st.expander(f"{display.icon} {display.title}", expanded=False):
            st.markdown(text or "_Not generated_")

    components.render_export_buttons(
        services.exporter,
        record.project_name,
        record.artifacts,
        record.id,
        key_prefix=f"history_{record.id}",
    )

    with st.container(border=True):
        confirm = st.checkbox(
            "I understand this permanently deletes the project.", key=f"confirm_del_{record.id}"
        )
        if st.button("🗑️ Delete project", key=f"del_{record.id}", disabled=not confirm):
            repo.delete_project(record.id)
            st.toast(f"Project #{record.id} deleted.")
            st.rerun()
