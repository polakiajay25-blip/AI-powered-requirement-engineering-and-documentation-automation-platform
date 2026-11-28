"""Headless Streamlit smoke tests (via AppTest) and logging formatter tests."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from docuai.config.settings import reload_settings
from docuai.container import get_container
from docuai.core.logging import JsonFormatter, get_logger

APP_SCRIPT = str(Path(__file__).resolve().parent.parent / "streamlit_app.py")
NAV_IDS = ("dashboard", "history", "templates", "analytics", "settings", "help")


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[object]:
    """Run the real Streamlit app against an isolated database with RAG disabled."""
    st_testing = pytest.importorskip("streamlit.testing.v1")
    import streamlit as st

    monkeypatch.setenv("DOCUAI_DATABASE__PATH", str(tmp_path / "ui.db"))
    monkeypatch.setenv("DOCUAI_RAG__ENABLED", "false")
    monkeypatch.setenv("DOCUAI_LOGGING__FILE_PATH", "")
    monkeypatch.setenv("DOCUAI_LLM__BASE_URL", "http://127.0.0.1:9")  # closed port: fast fail
    monkeypatch.setenv("DOCUAI_LLM__HEALTH_TIMEOUT_SECONDS", "0.5")

    def reset() -> None:
        reload_settings()
        get_container.cache_clear()
        st.cache_resource.clear()
        st.cache_data.clear()

    reset()
    yield st_testing.AppTest.from_file(APP_SCRIPT, default_timeout=60)
    reset()


def test_every_page_renders_without_exceptions(app) -> None:
    app.run()
    assert not app.exception
    for page_id in NAV_IDS:
        app.button(key=f"nav_{page_id}").click().run()
        assert not app.exception, f"page {page_id} raised {app.exception}"


def test_clear_button_resets_input_without_streamlit_api_error(app) -> None:
    app.run()
    app.text_area(key="idea_widget").input("Build an inventory management system").run()
    assert app.text_area(key="idea_widget").value
    clear = next(b for b in app.button if "Clear" in b.label)
    clear.click().run()
    assert not app.exception
    assert app.text_area(key="idea_widget").value == ""


def test_template_prefills_dashboard_input(app) -> None:
    app.run()
    app.button(key="nav_templates").click().run()
    app.button(key="tpl_0").click().run()
    assert not app.exception
    assert "e-commerce" in app.text_area(key="idea_widget").value.lower()


def test_generate_rejects_invalid_idea_before_calling_llm(app) -> None:
    app.run()
    app.text_area(key="idea_widget").input("hi").run()
    next(b for b in app.button if "Generate" in b.label).click().run()
    assert not app.exception
    assert app.error and "detailed" in app.error[0].value


# -- logging -----------------------------------------------------------------------------
def test_json_formatter_emits_structured_record() -> None:
    record = logging.LogRecord("docuai.test", logging.INFO, __file__, 1, "hello %s", ("x",), None)
    record.request_id = "abc"
    payload = json.loads(JsonFormatter().format(record))
    assert payload["message"] == "hello x"
    assert payload["level"] == "INFO"
    assert payload["extra"] == {"request_id": "abc"}


def test_get_logger_namespaces_under_docuai() -> None:
    assert get_logger("custom").name == "docuai.custom"
    assert get_logger("docuai.api").name == "docuai.api"
