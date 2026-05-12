"""Resolve how many questions the AI should generate from the user prompt."""

from __future__ import annotations

import re

_DEFAULT = 10
_CAP = 50

_PATTERNS: tuple[str, ...] = (
    r"(?i)\b(\d{1,2})\s*(?:вопрос|вопросов|questions?)\b",
    r"(?i)\b(?:создай|сгенерируй|сделай|generate|create|add)\s+(\d{1,2})\b",
    r"(?i)\b(?:ровно|exactly|about)\s+(\d{1,2})\b",
    r"(?i)\bn\s*=\s*(\d{1,2})\b",
    r"(?i)\b(\d{1,2})\s*(?:шт\.|штук|pcs)\b",
)


def resolve_target_question_count(prompt: str, *, default: int = _DEFAULT, cap: int = _CAP) -> int:
    p = (prompt or "").strip()
    for pat in _PATTERNS:
        m = re.search(pat, p)
        if m:
            n = int(m.group(1))
            return max(1, min(cap, n))
    return max(1, min(cap, default))
