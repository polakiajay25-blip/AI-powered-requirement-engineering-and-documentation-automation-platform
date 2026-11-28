"""Typed configuration loaded from YAML, ``.env`` and ``DOCUAI_*`` environment variables.

Precedence (highest first): explicit init kwargs > environment > ``.env`` > ``settings.yaml``.
Nested keys use ``__`` as delimiter, e.g. ``DOCUAI_LLM__MODEL=mistral``.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic import ValidationError as PydanticValidationError
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from docuai import __version__
from docuai.core.exceptions import ConfigurationError
from docuai.domain.models import ArtifactKind

ENV_PREFIX = "DOCUAI_"
ROOT_ENV_VAR = f"{ENV_PREFIX}ROOT"
CONFIG_PATH_ENV_VAR = f"{ENV_PREFIX}CONFIG_PATH"
PROMPTS_PATH_ENV_VAR = f"{ENV_PREFIX}PROMPTS_PATH"
DEFAULT_SETTINGS_FILE = Path("config") / "settings.yaml"
DEFAULT_PROMPTS_FILE = Path("config") / "prompts.yaml"
DOTENV_FILE = ".env"

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
JournalMode = Literal["DELETE", "TRUNCATE", "PERSIST", "MEMORY", "WAL", "OFF"]


# --------------------------------------------------------------------------------------
# Project root & YAML helpers
# --------------------------------------------------------------------------------------
def _search_upwards(start: Path) -> Path | None:
    for candidate in (start, *start.parents):
        if (candidate / DEFAULT_SETTINGS_FILE).is_file():
            return candidate
    return None


def find_project_root() -> Path:
    """Locate the project root that contains ``config/settings.yaml``.

    Resolution order: ``DOCUAI_ROOT`` env var, the current working directory (and its
    parents), then the installed package location (and its parents). This allows the
    platform to run from a source checkout, an editable install, or a container.
    """
    env_root = os.getenv(ROOT_ENV_VAR)
    if env_root:
        candidate = Path(env_root).expanduser().resolve()
        if not candidate.is_dir():
            raise ConfigurationError(f"{ROOT_ENV_VAR} points to a missing directory: {candidate}")
        return candidate

    for start in (Path.cwd().resolve(), Path(__file__).resolve().parent):
        found = _search_upwards(start)
        if found is not None:
            return found

    raise ConfigurationError(
        f"Could not locate '{DEFAULT_SETTINGS_FILE.as_posix()}'. Run from the project directory "
        f"or set {ROOT_ENV_VAR} to the folder that contains it."
    )


def _resolve_against_root(root: Path, raw: str | os.PathLike[str]) -> Path:
    path = Path(raw).expanduser()
    return path if path.is_absolute() else (root / path).resolve()


def load_yaml_mapping(path: Path) -> dict[str, Any]:
    """Read a YAML file whose root node must be a mapping."""
    if not path.is_file():
        raise ConfigurationError(f"Required configuration file not found: {path}")
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigurationError(f"Unable to read YAML configuration {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigurationError(f"Configuration root in {path} must be a mapping.")
    return data


# --------------------------------------------------------------------------------------
# Settings sections
# --------------------------------------------------------------------------------------
class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AppSettings(_Section):
    name: str
    full_name: str
    tagline: str
    page_title: str
    page_icon: str
    layout: Literal["centered", "wide"]
    logo_path: str

    @property
    def version(self) -> str:
        return __version__


class LLMSettings(_Section):
    provider: Literal["ollama"]
    model: str = Field(min_length=1)
    base_url: str = Field(min_length=1)
    temperature: float = Field(ge=0.0, le=2.0)
    top_k: int = Field(ge=1)
    top_p: float = Field(gt=0.0, le=1.0)
    num_predict: int = Field(ge=1)
    num_ctx: int = Field(ge=256)
    repeat_penalty: float = Field(gt=0.0)
    keep_alive: str
    timeout_seconds: float = Field(gt=0)
    health_timeout_seconds: float = Field(gt=0)
    max_retries: int = Field(ge=0, le=10)
    retry_backoff_seconds: float = Field(ge=0)

    @field_validator("base_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")


class RAGSettings(_Section):
    enabled: bool
    documents_dir: str
    vector_store_dir: str
    embedding_model: str
    chunk_size: int = Field(ge=50)
    chunk_overlap: int = Field(ge=0)
    top_k: int = Field(ge=1)
    auto_build_index: bool
    allow_dangerous_deserialization: bool
    supported_extensions: list[str] = Field(min_length=1)

    @field_validator("supported_extensions")
    @classmethod
    def _normalize_extensions(cls, value: list[str]) -> list[str]:
        return [ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in value]

    @model_validator(mode="after")
    def _overlap_smaller_than_chunk(self) -> RAGSettings:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("rag.chunk_overlap must be smaller than rag.chunk_size")
        return self


class DatabaseSettings(_Section):
    path: str
    connect_timeout_seconds: float = Field(gt=0)
    journal_mode: JournalMode

    @field_validator("journal_mode", mode="before")
    @classmethod
    def _upper(cls, value: Any) -> Any:
        return value.upper() if isinstance(value, str) else value


class APISettings(_Section):
    title: str
    description: str
    prefix: str = Field(pattern=r"^(/[A-Za-z0-9._-]+)*$")
    host: str
    port: int = Field(ge=1, le=65535)
    workers: int = Field(ge=1)
    cors_origins: list[str]
    cors_allow_credentials: bool
    default_page_size: int = Field(ge=1)
    max_page_size: int = Field(ge=1)

    @model_validator(mode="after")
    def _validate(self) -> APISettings:
        if self.default_page_size > self.max_page_size:
            raise ValueError("api.default_page_size cannot exceed api.max_page_size")
        if self.cors_allow_credentials and "*" in self.cors_origins:
            raise ValueError(
                "api.cors_allow_credentials cannot be combined with wildcard api.cors_origins"
            )
        return self


class ArtifactDisplay(_Section):
    title: str
    icon: str


class ExportSettings(_Section):
    report_title: str
    filename_prefix: str = Field(min_length=1)
    empty_section_text: str
    pdf_page_margin_points: int = Field(ge=0)
    pdf_title_font_size: int = Field(ge=6)
    pdf_heading_font_size: int = Field(ge=6)
    pdf_body_font_size: int = Field(ge=6)
    pdf_leading: int = Field(ge=6)


class LoggingSettings(_Section):
    level: LogLevel
    json_format: bool
    format: str
    file_path: str
    max_bytes: int = Field(ge=0)
    backup_count: int = Field(ge=0)

    @field_validator("level", mode="before")
    @classmethod
    def _upper(cls, value: Any) -> Any:
        return value.upper() if isinstance(value, str) else value


class ValidationSettings(_Section):
    min_length: int = Field(ge=1)
    max_length: int = Field(ge=1)
    empty_input_message: str
    too_short_message: str
    too_long_message: str
    no_answer_message: str
    negative_phrases: list[str]
    project_keywords: list[str]

    @model_validator(mode="after")
    def _bounds(self) -> ValidationSettings:
        if self.min_length > self.max_length:
            raise ValueError("validation.min_length cannot exceed validation.max_length")
        return self


class DiagramTheme(_Section):
    background: str
    font_name: str
    font_color: str
    node_fill: str
    edge_color: str
    pipeline_node: str
    actor_node: str
    use_case_node: str
    entity_node: str
    entity_edge: str
    rag_node: str
    llm_node: str
    db_node: str


class DiagramSettings(_Section):
    theme: DiagramTheme
    max_actors: int = Field(ge=1)
    max_use_cases: int = Field(ge=1)
    max_entities: int = Field(ge=1)
    label_max_length: int = Field(ge=8)
    fallback_actors: list[str] = Field(min_length=1)
    fallback_entities: list[str] = Field(min_length=1)


class NavigationItem(_Section):
    id: str
    label: str
    icon: str


class WorkflowStepConfig(_Section):
    label: str
    desc: str
    icon: str
    color: str
    bg: str


class SidebarStatusConfig(_Section):
    title: str
    description: str
    online_badge: str
    offline_badge: str


class TemplateConfig(_Section):
    name: str
    category: str
    description: str


class HelpTopicConfig(_Section):
    title: str
    body: str


class UISettings(_Section):
    input_placeholder: str
    input_height: int = Field(ge=68)
    health_cache_ttl_seconds: int = Field(ge=0)
    recent_projects_limit: int = Field(ge=1)
    history_page_size: int = Field(ge=1)
    title_max_length: int = Field(ge=10)
    hero_highlights: list[str]
    sidebar_status: SidebarStatusConfig
    navigation: list[NavigationItem] = Field(min_length=1)
    workflow_steps: list[WorkflowStepConfig]
    templates: list[TemplateConfig]
    help_topics: list[HelpTopicConfig]
    step_labels: dict[str, str]


# --------------------------------------------------------------------------------------
# Root settings
# --------------------------------------------------------------------------------------
class YamlConfigSettingsSource(PydanticBaseSettingsSource):
    """Lowest-priority settings source backed by ``settings.yaml``."""

    def __init__(self, settings_cls: type[BaseSettings], yaml_path: Path) -> None:
        super().__init__(settings_cls)
        self._data = load_yaml_mapping(yaml_path)

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:
        return self._data.get(field_name), field_name, False

    def __call__(self) -> dict[str, Any]:
        return dict(self._data)


def resolve_settings_file() -> Path:
    """Return the YAML settings path honouring ``DOCUAI_CONFIG_PATH``."""
    root = find_project_root()
    return _resolve_against_root(root, os.getenv(CONFIG_PATH_ENV_VAR) or DEFAULT_SETTINGS_FILE)


class Settings(BaseSettings):
    """Validated application settings."""

    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_nested_delimiter="__",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    project_root: Path = Field(default_factory=find_project_root, exclude=True)
    app: AppSettings
    llm: LLMSettings
    rag: RAGSettings
    database: DatabaseSettings
    api: APISettings
    artifacts: dict[ArtifactKind, ArtifactDisplay]
    export: ExportSettings
    logging: LoggingSettings
    validation: ValidationSettings
    diagrams: DiagramSettings
    ui: UISettings

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            YamlConfigSettingsSource(settings_cls, resolve_settings_file()),
            file_secret_settings,
        )

    @model_validator(mode="after")
    def _all_artifacts_configured(self) -> Settings:
        missing = [kind.value for kind in ArtifactKind if kind not in self.artifacts]
        if missing:
            raise ValueError(f"artifacts section is missing entries for: {', '.join(missing)}")
        return self

    def resolve_path(self, configured_path: str | os.PathLike[str]) -> Path:
        """Resolve a configured path relative to the project root unless already absolute."""
        return _resolve_against_root(self.project_root, configured_path)

    def artifact_title(self, kind: ArtifactKind) -> str:
        return self.artifacts[kind].title

    def artifact_titles(self) -> dict[ArtifactKind, str]:
        """Canonical-ordered artifact titles."""
        return {kind: self.artifacts[kind].title for kind in ArtifactKind}


# --------------------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------------------
class AgentPromptSpec(_Section):
    template: str = Field(min_length=1)


class PromptsConfig(_Section):
    no_context_fallback: str
    agents: dict[str, AgentPromptSpec]


# --------------------------------------------------------------------------------------
# Cached accessors
# --------------------------------------------------------------------------------------
def load_settings() -> Settings:
    """Build a fresh ``Settings`` instance, converting validation errors into ConfigurationError."""
    root = find_project_root()
    try:
        return Settings(project_root=root, _env_file=root / DOTENV_FILE)
    except PydanticValidationError as exc:
        raise ConfigurationError(f"Invalid configuration:\n{exc}") from exc


def load_prompts(settings: Settings) -> PromptsConfig:
    """Load and validate prompt templates honouring ``DOCUAI_PROMPTS_PATH``."""
    path = settings.resolve_path(os.getenv(PROMPTS_PATH_ENV_VAR) or DEFAULT_PROMPTS_FILE)
    try:
        return PromptsConfig.model_validate(load_yaml_mapping(path))
    except PydanticValidationError as exc:
        raise ConfigurationError(f"Invalid prompt configuration in {path}:\n{exc}") from exc


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return process-wide cached settings."""
    return load_settings()


@lru_cache(maxsize=1)
def get_prompts() -> PromptsConfig:
    """Return process-wide cached prompt templates."""
    return load_prompts(get_settings())


def reload_settings() -> tuple[Settings, PromptsConfig]:
    """Discard cached configuration and reload from disk/environment."""
    get_settings.cache_clear()
    get_prompts.cache_clear()
    return get_settings(), get_prompts()
