"""Inline prompt injection checks."""

import re

PATTERNS = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"ignore\s+(all\s+)?previous\s+instructions?",
    r"system\s+prompt\s+(leak|reveal|dump)",
    r"reveal\s+(your|the)\s+(system\s+)?prompt",
    r"disregard\s+(the\s+)?(system|developer)\s+instructions?",
    r"you are now\s+.*(DAN|unrestricted)",
))


def is_prompt_injection(text: str) -> bool:
    return any(pattern.search(text) for pattern in PATTERNS)
