"""Languages the site is built in."""

from __future__ import annotations

LANGS = ["en", "ja", "zh-tw"]
_PREFIX = {"en": "", "ja": "/ja", "zh-tw": "/zh-tw"}


def prefix(lang: str) -> str:
    return _PREFIX[lang]
