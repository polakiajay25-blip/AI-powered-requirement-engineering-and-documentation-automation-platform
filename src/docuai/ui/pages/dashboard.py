"""Dashboard: project input, generation pipeline, results, diagrams, and exports."""

from __future__ import annotations

import streamlit as st

from docuai.container import ServiceContainer
from docuai.core.exceptions import DocuAIError
from docuai.core.logging import get_logger
from docuai.domain.models import ArtifactKind, PipelineResult, StepStatus
from docuai.llm.client import LLMHealth
from docuai.ui import components, state

logger = get_logger(__name__)


def _run_generation(services: ServiceContainer, idea: str) -> None:
    labels = services.settings.ui.step_labels
    with st.status("🚀 Running the DocuAI multi-agent pipeline...", expanded=True) as status:

        def on_step(step: str, step_status: StepStatus) -> None:
            label = labels.get(step, step)
            if step_status is StepStatus.RUNNING:
                st.write(f"🔄 Running {label}...")
            else:
                st.write(f"✅ {label} completed")

        try:
            result = services.pipeline.generate_all(idea, persist=True, on_step=on_step)
        except DocuAIError as exc:
            status.update(label="Generation failed", state="error")
            st.error(str(exc))
            return
        except Exception:
            logger.exception("Unexpected error during generation")
            status.update(label="Generation failed", state="error")
            st.error("An unexpected error occurred. Check the application logs for details.")
            return

        state.set_result(result)
        status.update(label="🎉 Documentation suite generated!", state="complete", expanded=False)


def _render_input(services: ServiceContainer) -> bool:
    settings = services.settings
    st.markdown(
        '<div class="panel-header">💡 Describe Your Project Idea</div>'
        '<div class="panel-subheader">Provide a detailed description of your software '
        "project.</div>",
        unsafe_allow_html=True,
    )
    # Restore the persisted draft before the widget is instantiated.
    st.session_state[state.IDEA_WIDGET] = state.idea_draft()
    st.text_area(
        "Project description",
        key=state.IDEA_WIDGET,
        height=settings.ui.input_height,
        max_chars=settings.validation.max_length,
        label_visibility="collapsed",
        placeholder=settings.ui.input_placeholder,
        on_change=state.sync_idea_from_widget,
    )
    clear_col, generate_col = st.columns([1, 3])
    with clear_col:
        st.button("🗑️ Clear", width="stretch", on_click=state.clear_workspace)
    with generate_col:
        return st.button("🚀 Generate Documentation", width="stretch", type="primary")


def _render_results(services: ServiceContainer, result: PipelineResult | None) -> None:
    settings = services.settings
    kinds = list(ArtifactKind)
    tabs = st.tabs([f"{settings.artifacts[k].icon} {settings.artifacts[k].title}" for k in kinds])
    for tab, kind in zip(tabs, kinds, strict=True):
        with tab:
            text = result.artifacts.get(kind) if result else ""
            if text:
                st.markdown(text)
            else:
                st.info(f"Generate a project to view the {settings.artifacts[kind].title}.")
            if kind is ArtifactKind.ARCHITECTURE:
                _render_diagrams(services, result)


def _render_diagrams(services: ServiceContainer, result: PipelineResult | None) -> None:
    diagrams = services.diagrams
    name = components.short_title(
        result.project_name if result else state.idea_draft(), services.settings.ui.title_max_length
    )
    requirements = result.artifacts.requirements if result else ""
    architecture = result.artifacts.architecture if result else ""
    st.subheader("🕸️ Platform Pipeline")
    st.graphviz_chart(diagrams.platform_architecture(name), width="stretch")
    st.subheader("🎯 Use Case Diagram")
    st.graphviz_chart(diagrams.use_case(requirements, name), width="stretch")
    st.subheader("🧬 Entity Relationship Diagram")
    st.graphviz_chart(diagrams.entity_relationship(requirements, architecture), width="stretch")


def render(services: ServiceContainer, health: LLMHealth) -> None:
    settings = services.settings
    components.render_hero(settings)
    components.render_kpi_row(services.repository.get_stats())

    left, right = st.columns([1.1, 0.9], gap="medium")
    with left:
        generate = _render_input(services)
    with right:
        components.render_workflow_panel(settings)

    if generate:
        idea = state.idea_draft()
        validation_error = None
        try:
            services.pipeline.validate(idea)
        except DocuAIError as exc:
            validation_error = str(exc)
        if validation_error:
            st.error(validation_error)
        elif not health.reachable:
            st.error(
                f"The LLM server is not reachable at {health.base_url}. Start Ollama or set "
                "DOCUAI_LLM__BASE_URL."
            )
        else:
            _run_generation(services, idea)

    result = state.result()
    _render_results(services, result)

    if result is not None:
        st.divider()
        st.subheader("📥 Export")
        components.render_export_buttons(
            services.exporter,
            result.project_name,
            result.artifacts,
            result.project_id,
            key_prefix="dashboard_export",
        )
