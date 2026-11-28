"""Cross-cutting utilities: exceptions, logging, and input validation.

Submodules are imported explicitly (``docuai.core.validation`` etc.) to keep this package
free of import-time dependencies on configuration.
"""

from docuai.core.exceptions import (
    ConfigurationError,
    DocuAIError,
    ExportError,
    LLMError,
    LLMTimeoutError,
    LLMUnavailableError,
    NotFoundError,
    PersistenceError,
    RAGError,
    ValidationError,
)

__all__ = [
    "ConfigurationError",
    "DocuAIError",
    "ExportError",
    "LLMError",
    "LLMTimeoutError",
    "LLMUnavailableError",
    "NotFoundError",
    "PersistenceError",
    "RAGError",
    "ValidationError",
]
