"""Streamlit entrypoint. Launch with ``streamlit run streamlit_app.py``."""

from __future__ import annotations

import streamlit as st

from docuai.core.exceptions import ConfigurationError, DocuAIError
from docuai.ui import components, resources, state
from docuai.ui.pages import PAGES


def main() -> None:
    """Render the DocuAI web interface."""
    try:
        services = resources.container()
    except DocuAIError as exc:
        st.set_page_config(page_title="DocuAI - configuration error")
        st.error(f"DocuAI failed to start: {exc}")
        st.stop()

    settings = services.settings
    st.set_page_config(
        page_title=settings.app.page_title,
        page_icon=settings.app.page_icon,
        layout=settings.app.layout,
    )

    unknown = [item.id for item in settings.ui.navigation if item.id not in PAGES]
    if unknown:
        raise ConfigurationError(
            f"ui.navigation references unknown page ids {unknown}; valid ids: {sorted(PAGES)}"
        )
    nav = list(settings.ui.navigation)

    state.init(default_page=nav[0].id)
    components.inject_global_styles()

    health = resources.llm_health(services)
    components.render_sidebar(settings, nav, health)

    page = state.current_page()
    renderer = PAGES.get(page) or PAGES[nav[0].id]
    renderer(services, health)
