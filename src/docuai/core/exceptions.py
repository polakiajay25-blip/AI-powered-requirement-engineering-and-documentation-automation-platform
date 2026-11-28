"""Domain-specific exception hierarchy for DocuAI.

Every exception raised deliberately by the platform derives from :class:`DocuAIError`,
so entrypoints can map failures to user-facing messages and status codes in one place.
"""


class DocuAIError(Exception):
    """Base exception for all DocuAI platform errors."""


class ConfigurationError(DocuAIError):
    """Configuration or prompt files are missing or invalid."""


class ValidationError(DocuAIError):
    """User input failed validation."""


class NotFoundError(DocuAIError):
    """A requested resource does not exist."""


class LLMError(DocuAIError):
    """The LLM produced an unusable result or failed unexpectedly."""


class LLMUnavailableError(LLMError):
    """The configured LLM service could not be reached."""


class LLMTimeoutError(LLMError):
    """An LLM invocation exceeded its configured timeout."""


class RAGError(DocuAIError):
    """Vector store indexing or retrieval failed."""


class PersistenceError(DocuAIError):
    """A database operation failed."""


class ExportError(DocuAIError):
    """Rendering a TXT, DOCX, or PDF export failed."""
