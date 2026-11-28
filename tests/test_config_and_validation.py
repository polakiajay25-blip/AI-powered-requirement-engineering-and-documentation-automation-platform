"""Configuration loading/precedence and project-idea validation rules."""

from __future__ import annotations

from pathlib import Path

import pytest

from docuai import __version__
from docuai.config.settings import (
    find_project_root,
    get_prompts,
    get_settings,
    load_settings,
    reload_settings,
)
from docuai.core.exceptions import ConfigurationError, ValidationError
from docuai.core.validation import require_valid_project, validate_project_request
from docuai.domain.models import ArtifactKind


# -- configuration ---------------------------------------------------------------------
def test_yaml_settings_and_prompts_load(base_settings, prompts) -> None:
    assert base_settings.app.name == "DocuAI"
    assert base_settings.app.version == __version__
    assert set(base_settings.artifacts) == set(ArtifactKind)
    assert {"analyst", "requirement", "documentation", "architecture", "qa"} <= set(prompts.agents)


def test_cached_accessors_do_not_deadlock() -> None:
    settings, prompts = reload_settings()
    assert get_settings() is settings
    assert get_prompts() is prompts


def test_env_overrides_yaml(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUAI_LLM__MODEL", "mistral-custom")
    monkeypatch.setenv("DOCUAI_LOGGING__LEVEL", "debug")
    settings = load_settings()
    assert settings.llm.model == "mistral-custom"
    assert settings.logging.level == "DEBUG"


def test_invalid_env_value_raises_configuration_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUAI_LLM__TEMPERATURE", "9")
    with pytest.raises(ConfigurationError, match="temperature"):
        load_settings()


def test_cors_credentials_with_wildcard_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUAI_API__CORS_ALLOW_CREDENTIALS", "true")
    with pytest.raises(ConfigurationError, match="cors"):
        load_settings()


def test_project_root_env_must_exist(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DOCUAI_ROOT", str(tmp_path / "missing"))
    with pytest.raises(ConfigurationError):
        find_project_root()


def test_project_root_found_from_any_cwd(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("DOCUAI_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)
    assert (find_project_root() / "config" / "settings.yaml").is_file()


def test_relative_paths_resolve_against_root(base_settings) -> None:
    assert base_settings.resolve_path("data/x.db") == base_settings.project_root / "data" / "x.db"
    absolute = Path.cwd().resolve() / "abs.db"
    assert base_settings.resolve_path(absolute) == absolute


# -- validation ------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text",
    [
        "Build a cloud inventory management system",
        "A mobile app for booking yoga classes",
        "Line one: an e-commerce platform\nLine two: with payments",
    ],
)
def test_accepts_project_ideas(base_settings, text: str) -> None:
    assert validate_project_request(text, base_settings.validation).is_valid


@pytest.mark.parametrize(
    "text",
    [None, "", "   ", "hi", "tell me about yourself", "what is the weather today in paris"],
)
def test_rejects_non_project_input(base_settings, text) -> None:
    assert not validate_project_request(text, base_settings.validation).is_valid


def test_keywords_match_word_prefix_not_substring(base_settings) -> None:
    rules = base_settings.validation
    assert not validate_project_request("I am very happy about the weather", rules).is_valid
    assert validate_project_request("Two companion apps for gardeners", rules).is_valid


def test_too_long_rejected(base_settings) -> None:
    rules = base_settings.validation
    result = validate_project_request("app " * rules.max_length, rules)
    assert not result.is_valid
    assert result.message == rules.too_long_message


def test_require_valid_project_preserves_layout(base_settings) -> None:
    text = "  Inventory system\r\n- tracks stock  "
    assert (
        require_valid_project(text, base_settings.validation) == "Inventory system\n- tracks stock"
    )
    with pytest.raises(ValidationError):
        require_valid_project("hi", base_settings.validation)
