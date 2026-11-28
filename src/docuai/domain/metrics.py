"""Pure functions deriving metrics from generated document text."""

from __future__ import annotations

import re

_REQUIREMENT_ID = re.compile(r"\bFR-\d+\b", re.IGNORECASE)
_TEST_CASE_ID = re.compile(r"\b(?:FT|IT|AT)-\d+\b", re.IGNORECASE)


def count_requirements(text: str) -> int:
    """Number of distinct functional requirement IDs (``FR-01``...)."""
    return len({m.upper() for m in _REQUIREMENT_ID.findall(text or "")})


def count_test_cases(text: str) -> int:
    """Number of distinct functional/integration/acceptance test IDs (``FT-01``...)."""
    return len({m.upper() for m in _TEST_CASE_ID.findall(text or "")})
