"""Generated ink covers: each plugin always gets the same cover, chosen from its id."""

from __future__ import annotations

import hashlib
import re

SHADES = ["#242424", "#2F2F2D", "#3B3B38", "#4A4945", "#57564F", "#6E6D68"]


def _title_size(name: str) -> int:
    """Largest size at which the longest word still fits a 124-px cover (about 99 px of text)."""
    longest = max((len(w) for w in re.split(r"[\s\-_.]+", name) if w), default=0)
    size = 18 if longest <= 9 else 16 if longest <= 11 else 14 if longest <= 12 else 13 if longest <= 13 else 12 if longest <= 14 else 11
    return min(size, 13) if len(name) >= 24 else size


def cover(plugin_id: str, name: str) -> dict:
    h = hashlib.sha256(plugin_id.encode()).digest()
    outlined = h[0] % 3 == 0
    return {
        "style": "outline" if outlined else "shade",
        "shade": None if outlined else SHADES[h[1] % len(SHADES)],
        "height": 164 + h[2] % 21,
        "title": re.sub(r"([-_.])", "\\1\u200b", name),  # lets long names wrap at separators, never mid-word
        "title_size": _title_size(name),
    }
