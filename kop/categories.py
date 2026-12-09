"""Plugin categories and a first guess from the repo's name, description and topics."""

from __future__ import annotations

import re

from kop.models import RepoDetails

CATEGORIES = [
    "interface",
    "library",
    "reading",
    "sync",
    "dictionary",
    "sleep-screen",
    "book-sources",
    "ai",
    "tools",
    "other",
]

# First match wins; checked against name, description and topics. The weekly session can override in plugin_meta.json.
CATEGORY_RULES = [
    ("ai", ["ai ", "ai-", "llm", "gpt", "openai", "chatgpt", "claude", "gemini", "assistant"]),
    ("sync", ["sync", "hardcover", "goodreads", "readwise", "calibre", "kosync", "progress", "highlight export", "export highlights", "obsidian", "notion", "zotero", "annotation", "notes"]),
    ("dictionary", ["dictionar", "anki", "vocabular", "translat", "flashcard", "lookup"]),
    ("sleep-screen", ["screensaver", "sleep", "wallpaper", "lock screen", "lockscreen"]),
    ("book-sources", ["opds", "source", "novel", "legado", "weread", "store", "download", "library genesis", "rss", "news", "wallabag", "libby", "manga", "comic", "jellyfin", "readeck"]),
    ("library", ["bookshelf", "shelf", "library", "collection", "file browser", "filebrowser", "cover", "metadata"]),
    ("interface", ["ui", "menu", "theme", "icon", "home screen", "homescreen", "status bar", "statusbar", "footer", "header", "bookends", "font", "gesture", "zen", "settings", "keyboard", "layout", "swipe", "animation", "style"]),
    ("reading", ["read", "page", "tts", "speech", "statistic", "time left", "progress bar", "chapter", "bionic", "focus"]),
    ("tools", ["tool", "ssh", "wifi", "usb", "backup", "terminal", "localsend", "send", "transfer", "update", "appstore", "app store", "patch", "calendar", "weather", "clock", "browser", "remote", "telegram", "tailscale", "pin"]),
]


def guess_category(d: RepoDetails) -> str:
    name = d.name.lower().replace(".koplugin", "").replace("_", " ").replace("-", " ")
    text = " ".join([name, (d.description or "").lower(), " ".join(d.topics).lower().replace("-", " ")])
    text = re.sub(r"koreader|koplugin|kindle|kobo|e ?reader|plugin", " ", text)
    for cat, words in CATEGORY_RULES:
        if any((w.strip() in text) if len(w.strip()) >= 4 else re.search(r"\b" + re.escape(w.strip()) + r"\b", text)
               for w in words):
            return cat
    return "other"
