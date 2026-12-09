"""Data contract shared by the crawler, packager, API and site builder."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from kop.i18n import prefix

FEATURED_STARS = 10
LISTED_STARS = 2
FRESH_DAYS = 365

Level = Literal["listed", "known"]


@dataclass
class Release:
    tag: str
    published_at: str
    zip_assets: list[str]  # download URLs of .zip assets, .koplugin-named first


@dataclass
class RepoDetails:
    node_id: str
    owner: str
    name: str
    url: str
    description: str | None
    stars: int
    pushed_at: str
    created_at: str
    is_fork: bool
    is_archived: bool
    has_readme: bool
    plugin_dirs: list[str]
    has_meta_lua: bool
    default_branch: str
    license: str | None
    topics: list[str]
    latest_release: Release | None
    head_oid: str
    head_date: str
    discovered_by: list[str] = field(default_factory=list)

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"


def id_segment(text: str) -> str:
    s = text.lower()
    if s.endswith(".koplugin"):
        s = s[: -len(".koplugin")]
    s = re.sub(r"[^a-z0-9._-]+", "-", s)
    return s.strip("-._")


def plugin_id(owner: str, repo: str) -> str:
    return f"{id_segment(owner)}/{id_segment(repo)}"


@dataclass
class Plugin:
    id: str  # "owner/name"
    details: RepoDetails
    level: Level
    featured: bool
    maintained: bool
    category: str

    @property
    def name(self) -> str:
        n = self.details.name
        return n[: -len(".koplugin")] if n.lower().endswith(".koplugin") else n

    @property
    def version(self) -> str:
        d = self.details
        if d.latest_release:
            return d.latest_release.tag
        return f"{d.head_date[:10]}-{d.head_oid[:7] or d.default_branch}"

    @property
    def ref(self) -> str:
        d = self.details
        return d.latest_release.tag if d.latest_release else (d.head_oid or d.default_branch)

    @property
    def folder(self) -> str:
        d = self.details
        if d.plugin_dirs:
            return d.plugin_dirs[0]
        if d.name.lower().endswith(".koplugin"):
            return d.name
        return f"{d.name}.koplugin"

    @property
    def upstream_url(self) -> str:
        d = self.details
        base = f"https://github.com/{d.owner}/{d.name}/archive"
        if d.latest_release:
            if d.latest_release.zip_assets:
                return d.latest_release.zip_assets[0]
            return f"{base}/refs/tags/{d.latest_release.tag}.zip"
        return f"{base}/{d.head_oid}.zip" if d.head_oid else f"{base}/refs/heads/{d.default_branch}.zip"

    def path(self, lang: str = "en") -> str:
        return f"{prefix(lang)}/plugin/{self.id}"
