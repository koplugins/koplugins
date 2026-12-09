"""Languages the site is built in, their interface strings and text limits."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

SITE = "https://koplugins.com"
LANGS = ["en", "ja", "zh-tw"]
KEY_PAGES = ["home", "install", "about"]
HTML_LANG = {"en": "en", "ja": "ja", "zh-tw": "zh-Hant-TW"}
HREFLANG = {"en": "en", "ja": "ja", "zh-tw": "zh-TW"}
_CJK_LIMITS = {"title": (15, 32), "description": (50, 110)}
TEXT_LIMITS = {"en": {"title": (30, 60), "description": (120, 160)}, "ja": _CJK_LIMITS, "zh-tw": _CJK_LIMITS}
_PREFIX = {"en": "", "ja": "/ja", "zh-tw": "/zh-tw"}
STRINGS_DIR = Path(__file__).parent / "site" / "strings"


def prefix(lang: str) -> str:
    return _PREFIX[lang]


def url(lang: str, path: str) -> str:
    return SITE + prefix(lang) + ("/" if path in ("", "/") else path)


@lru_cache(maxsize=None)
def strings(lang: str) -> dict:
    return json.loads((STRINGS_DIR / f"{lang}.json").read_text())
