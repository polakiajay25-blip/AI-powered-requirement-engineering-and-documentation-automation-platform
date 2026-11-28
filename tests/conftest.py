"""Shared pytest fixtures: isolated settings, fake LLM backend, and wired containers."""

from __future__ import annotations

from pathlib import Path

import pytest

from docuai.config.settings import PromptsConfig, Settings, load_prompts, load_settings
from docuai.container import ServiceContainer, build_container
from tests.helpers import FakeBackend, FakeContextProvider, isolate


@pytest.fixture(scope="session")
def base_settings() -> Settings:
    return load_settings()


@pytest.fixture(scope="session")
def prompts(base_settings: Settings) -> PromptsConfig:
    return load_prompts(base_settings)


@pytest.fixture
def settings(base_settings: Settings, tmp_path: Path) -> Settings:
    return isolate(base_settings, tmp_path)


@pytest.fixture
def backend() -> FakeBackend:
    return FakeBackend()


@pytest.fixture
def context_provider() -> FakeContextProvider:
    return FakeContextProvider()


@pytest.fixture
def container(
    settings: Settings,
    prompts: PromptsConfig,
    backend: FakeBackend,
    context_provider: FakeContextProvider,
) -> ServiceContainer:
    return build_container(
        settings, prompts, llm_backend=backend, context_provider=context_provider
    )
