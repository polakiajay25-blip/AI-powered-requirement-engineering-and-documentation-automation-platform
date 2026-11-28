"""Configurable validation rules for incoming software project requests."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from docuai.config.settings import ValidationSettings
from docuai.core.exceptions import ValidationError


@dataclass(frozen=True)
class ValidationResult:
    """Outcome of validating a project idea."""

    is_valid: bool
    message: str
    normalized_text: str


@lru_cache(maxsize=32)
def _phrase_pattern(phrases: tuple[str, ...], whole_word: bool) -> re.Pattern[str] | None:
    """Compile a case-insensitive alternation honouring word boundaries.

    Keywords match on a word *prefix* (``app`` matches ``apps``/``application`` but not
    ``happy``); negative phrases must match whole words.
    """
    cleaned = [re.escape(p.strip()) for p in phrases if p.strip()]
    if not cleaned:
        return None
    suffix = r"\b" if whole_word else ""
    return re.compile(rf"\b(?:{'|'.join(cleaned)}){suffix}", re.IGNORECASE)


def _normalize(text: str) -> str:
    """Trim outer whitespace and normalise line endings while preserving the author's layout."""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def validate_project_request(text: object, rules: ValidationSettings) -> ValidationResult:
    """Validate a project idea against length, negative-phrase, and keyword rules."""
    if not isinstance(text, str) or not text.strip():
        return ValidationResult(False, rules.empty_input_message, "")

    normalized = _normalize(text)

    if len(normalized) < rules.min_length:
        return ValidationResult(False, rules.too_short_message, normalized)
    if len(normalized) > rules.max_length:
        return ValidationResult(False, rules.too_long_message, normalized)

    negative = _phrase_pattern(tuple(rules.negative_phrases), whole_word=True)
    if negative is not None and negative.search(normalized):
        return ValidationResult(False, rules.no_answer_message, normalized)

    keywords = _phrase_pattern(tuple(rules.project_keywords), whole_word=False)
    if keywords is not None and not keywords.search(normalized):
        return ValidationResult(False, rules.no_answer_message, normalized)

    return ValidationResult(True, "", normalized)


def require_valid_project(text: object, rules: ValidationSettings) -> str:
    """Return the normalized project idea or raise :class:`ValidationError`."""
    result = validate_project_request(text, rules)
    if not result.is_valid:
        raise ValidationError(result.message)
    return result.normalized_text
