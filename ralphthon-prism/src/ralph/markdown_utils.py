"""Shared markdown parsing utilities for Ralph state files.

These functions are used across multiple modules to parse the structured
markdown format that Ralph uses for state management. Centralizing them
ensures consistent behavior and avoids subtle divergence between copies.
"""

from __future__ import annotations

import re
from pathlib import Path

# Placeholder identifiers that should be ignored during parsing.
# These appear in templates before the agent fills in real values.
PLACEHOLDER_IDENTIFIERS = {
    "story-id",
    "exploration-id",
    "opp-id",
    "opp:id",
    "constraint:id",
    "obs:id",
    "explore:watch-opportunity",
    "opp:watchlist",
}


def read_file(path: Path) -> str:
    """Read a file, returning empty string if it doesn't exist."""
    try:
        return path.read_text()
    except FileNotFoundError:
        return ""


def extract_section(text: str, heading: str) -> str:
    """Extract the body of a markdown section between its heading and the next ## heading (or EOF)."""
    match = re.search(rf"{re.escape(heading)}\n(?P<body>.*?)(?:\n## |\Z)", text, re.DOTALL)
    return match.group("body") if match else ""


def bullet_lines(body: str) -> list[str]:
    """Extract all bullet-point lines (starting with '- ') from a section body."""
    return [line.strip() for line in body.splitlines() if line.strip().startswith("- ")]


def is_none_marker(line: str) -> bool:
    """Check if a bullet line is a placeholder '(none)' marker."""
    return line.strip().lower() in {"- (none)", "- none"}


def is_placeholder_identifier(identifier: str) -> bool:
    """Check if an identifier is a template placeholder that should be skipped."""
    return identifier.strip().lower() in PLACEHOLDER_IDENTIFIERS


def float_after(label: str, text: str, default: float = 0.0) -> float:
    """Extract a numeric value after a '- Label: value' pattern."""
    match = re.search(rf"- {re.escape(label)}:\s*(-?\d+(?:\.\d+)?)", text)
    return float(match.group(1)) if match else default


def text_after(label: str, text: str) -> str:
    """Extract text value after a '- Label: value' pattern."""
    match = re.search(rf"- {re.escape(label)}:[ \t]*(.*)", text)
    return match.group(1).strip() if match else ""


def replace_section(text: str, heading: str, body: str) -> str:
    """Replace the body of a markdown section, preserving surrounding structure."""
    cleaned_body = body.strip()
    pattern = rf"(?P<prefix>{re.escape(heading)}\n)(?P<body>.*?)(?P<suffix>\n## |\Z)"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        replacement = f"{match.group('prefix')}{cleaned_body}{match.group('suffix')}"
        # Use a lambda to avoid regex backreference interpretation in the replacement string
        return re.sub(pattern, lambda _: replacement, text, count=1, flags=re.DOTALL)
    return text.rstrip() + f"\n\n{heading}\n{cleaned_body}\n"
