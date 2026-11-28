"""Typed accessors for Streamlit session state."""

from __future__ import annotations

from typing import Any, Final

import streamlit as st

from docuai.domain.models import PipelineResult

PAGE: Final = "page"
IDEA_DRAFT: Final = "idea_draft"
IDEA_WIDGET: Final = "idea_widget"
RESULT: Final = "result"


def init(default_page: str) -> None:
    defaults: dict[str, Any] = {PAGE: default_page, IDEA_DRAFT: "", RESULT: None}
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def current_page() -> str:
    return str(st.session_state[PAGE])


def navigate(page_id: str) -> None:
    """Callback-safe navigation (Streamlit reruns automatically after callbacks)."""
    st.session_state[PAGE] = page_id


def idea_draft() -> str:
    return str(st.session_state[IDEA_DRAFT])


def set_idea_draft(text: str) -> None:
    st.session_state[IDEA_DRAFT] = text


def sync_idea_from_widget() -> None:
    """``on_change`` callback persisting the text area so it survives page switches."""
    st.session_state[IDEA_DRAFT] = st.session_state.get(IDEA_WIDGET, "")


def result() -> PipelineResult | None:
    value = st.session_state.get(RESULT)
    return value if isinstance(value, PipelineResult) else None


def set_result(value: PipelineResult | None) -> None:
    st.session_state[RESULT] = value


def clear_workspace() -> None:
    """``on_click`` callback resetting input and generated output."""
    st.session_state[IDEA_DRAFT] = ""
    st.session_state[IDEA_WIDGET] = ""
    st.session_state[RESULT] = None
