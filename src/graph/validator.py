"""
OutputValidator — validates agent outputs before they enter the graph state.
Fixes common LLM formatting failures (missing scores, empty fields, etc.)
"""

from __future__ import annotations
import re
from src.logger import get_logger

logger = get_logger("graph.validator")


class ValidationError(Exception):
    pass


def validate_confidence_score(raw: str) -> float:
    """
    Robustly extract a float 0.0-1.0 from messy LLM output.
    Handles: "0.72", "72%", "72", "Score: 0.72", bold markdown, etc.
    """
    if not raw:
        logger.warning("Empty confidence score — defaulting to 0.5")
        return 0.5

    # Strip markdown and whitespace
    cleaned = re.sub(r"[*_`#]", "", raw).strip()

    # Try to find a decimal like 0.72 or .72
    match = re.search(r"\b(0?\.\d+|\d+\.\d+)\b", cleaned)
    if match:
        val = float(match.group())
        return max(0.0, min(1.0, val))

    # Try percentage like 72% or 72
    match = re.search(r"\b(\d{1,3})\s*%?\b", cleaned)
    if match:
        val = float(match.group(1))
        if val > 1.0:
            val = val / 100.0
        return max(0.0, min(1.0, val))

    logger.warning(f"Could not parse confidence from: {raw!r} — defaulting to 0.5")
    return 0.5


def validate_list_field(raw: str) -> list[str]:
    """Parse a bullet/numbered list from LLM output into a clean Python list."""
    if not raw:
        return []
    lines = []
    for line in raw.split("\n"):
        stripped = line.strip().lstrip("-•*123456789.)").strip()
        if stripped and len(stripped) > 3:
            lines.append(stripped)
    return lines


def validate_non_empty(value: str, field_name: str, fallback: str) -> str:
    """Ensure a string field is not empty, using fallback if needed."""
    if not value or not value.strip():
        logger.warning(f"Field '{field_name}' was empty — using fallback")
        return fallback
    return value.strip()
