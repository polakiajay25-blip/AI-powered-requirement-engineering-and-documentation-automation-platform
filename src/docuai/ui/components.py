"""Reusable, configuration-driven Streamlit presentation components."""

from __future__ import annotations

import base64
from functools import lru_cache
from html import escape
from importlib.resources import files

import streamlit as st

from docuai.config.settings import NavigationItem, Settings
from docuai.domain.models import DashboardStats, ExportFormat, ProjectArtifacts
from docuai.llm.client import LLMHealth
from docuai.services.exporter import ExportService
from docuai.ui import resources, state

_STYLESHEET = "styles.css"
_EXPORT_LABELS = {
    ExportFormat.TXT: "📄 TXT",
    ExportFormat.DOCX: "📝 DOCX",
    ExportFormat.PDF: "📕 PDF",
}
_LOGO_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
}


@lru_cache(maxsize=1)
def _stylesheet() -> str:
    return files("docuai.ui.static").joinpath(_STYLESHEET).read_text(encoding="utf-8")


def inject_global_styles() -> None:
    st.markdown(f"<style>{_stylesheet()}</style>", unsafe_allow_html=True)


def _logo_markup(settings: Settings) -> str:
    path = settings.resolve_path(settings.app.logo_path)
    mime = _LOGO_MIME.get(path.suffix.lower())
    if mime and path.is_file():
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return f'<img class="sidebar-custom-logo" alt="logo" src="data:{mime};base64,{encoded}">'
    return f'<span class="sidebar-logo-glyph">{escape(settings.app.page_icon)}</span>'


def render_sidebar(settings: Settings, nav: list[NavigationItem], health: LLMHealth) -> None:
    """Brand, navigation, and live LLM status."""
    with st.sidebar:
        st.markdown(
            f'<div class="sidebar-logo-container">{_logo_markup(settings)}'
            f'<div class="sidebar-brand-text">{escape(settings.app.name)}'
            f"<span>v{escape(settings.app.version)}</span></div></div>",
            unsafe_allow_html=True,
        )
        current = state.current_page()
        for item in nav:
            st.button(
                f"{item.icon}  {item.label}",
                key=f"nav_{item.id}",
                width="stretch",
                type="primary" if item.id == current else "secondary",
                on_click=state.navigate,
                args=(item.id,),
            )

        cfg = settings.ui.sidebar_status
        if health.reachable:
            badge_class = "online"
            badge = f"● {escape(cfg.online_badge)} ({escape(health.configured_model)})"
        else:
            badge_class = "offline"
            badge = f"● {escape(cfg.offline_badge)}"
        st.markdown(
            f'<div class="status-card"><div class="status-card-title">{escape(cfg.title)}</div>'
            f'<p class="status-card-desc">{escape(cfg.description)}</p>'
            f'<div class="status-badge {badge_class}">{badge}</div></div>',
            unsafe_allow_html=True,
        )


def render_hero(settings: Settings) -> None:
    tags = "".join(
        f'<div class="check-item">✔ {escape(tag)}</div>' for tag in settings.ui.hero_highlights
    )
    st.markdown(
        f'<div class="hero-container"><h1>{escape(settings.app.full_name)}</h1>'
        f"<p>{escape(settings.app.tagline)}</p>"
        f'<div class="check-tags">{tags}</div></div>',
        unsafe_allow_html=True,
    )


def render_kpi_row(stats: DashboardStats) -> None:
    cards = (
        ("Total Projects", stats.total_projects, "📊", "kpi-blue"),
        ("Requirements Generated", stats.total_requirements, "⚙️", "kpi-green"),
        ("SRS Documents", stats.total_srs_documents, "📝", "kpi-violet"),
        ("Test Cases Generated", stats.total_test_cases, "🧪", "kpi-orange"),
    )
    html = "".join(
        f'<div class="kpi-card"><div class="kpi-icon-circle {css}">{icon}</div>'
        f'<div><div class="kpi-title">{escape(title)}</div>'
        f'<div class="kpi-value">{value:,}</div></div></div>'
        for title, value, icon, css in cards
    )
    st.markdown(f'<div class="kpi-row">{html}</div>', unsafe_allow_html=True)


def render_workflow_panel(settings: Settings) -> None:
    nodes = "".join(
        f'<div class="flow-node"><div class="flow-circle" '
        f'style="background: {escape(s.bg)}; color: {escape(s.color)};">{escape(s.icon)}</div>'
        f'<div class="flow-label">{escape(s.label)}</div>'
        f'<div class="flow-desc">{escape(s.desc)}</div></div>'
        for s in settings.ui.workflow_steps
    )
    st.markdown(
        f'<div class="panel-box"><div class="panel-header">{escape(settings.app.name)} Workflow'
        f'</div><div class="flow-wrapper">{nodes}</div></div>',
        unsafe_allow_html=True,
    )


def render_export_buttons(
    exporter: ExportService,
    project_name: str,
    artifacts: ProjectArtifacts,
    project_id: int | None,
    key_prefix: str,
) -> None:
    """One download button per export format (renders are memoized)."""
    columns = st.columns(len(ExportFormat))
    for column, fmt in zip(columns, ExportFormat, strict=True):
        document = resources.export_document(exporter, fmt, project_name, artifacts, project_id)
        with column:
            st.download_button(
                _EXPORT_LABELS[fmt],
                data=document.content,
                file_name=document.filename,
                mime=document.media_type,
                key=f"{key_prefix}_{fmt.value}",
                width="stretch",
            )


def short_title(text: str, max_length: int) -> str:
    """First line of a project idea, truncated for display."""
    first = (text.strip().splitlines() or [""])[0].strip()
    return first if len(first) <= max_length else first[: max_length - 1].rstrip() + "…"
