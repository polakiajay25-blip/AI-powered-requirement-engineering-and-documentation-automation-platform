"""Page registry: maps navigation IDs (from settings.yaml) to renderers."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from docuai.container import ServiceContainer
from docuai.llm.client import LLMHealth
from docuai.ui.pages import dashboard, history, secondary

PageRenderer = Callable[[ServiceContainer, LLMHealth], None]

PAGES: Mapping[str, PageRenderer] = {
    "dashboard": dashboard.render,
    "history": history.render,
    "templates": secondary.render_templates,
    "analytics": secondary.render_analytics,
    "settings": secondary.render_settings,
    "help": secondary.render_help,
}

__all__ = ["PAGES", "PageRenderer"]
