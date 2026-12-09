"""The quality bar: listed (own page), known (search and catalog only) or ignored."""

from __future__ import annotations

from datetime import date

from kop.models import FEATURED_STARS, FRESH_DAYS, LISTED_STARS, RepoDetails


def is_plugin(d: RepoDetails) -> bool:
    zip_names = [u.rsplit("/", 1)[-1].lower() for u in (d.latest_release.zip_assets if d.latest_release else [])]
    return d.has_meta_lua or bool(d.plugin_dirs) or any(".koplugin" in n for n in zip_names)


def is_denied(d: RepoDetails, denylist: dict) -> bool:
    return d.full_name.lower() in {r.lower() for r in denylist.get("repos", [])}


def _fresh(d: RepoDetails, today: date) -> bool:
    if not d.pushed_at:
        return False
    return (today - date.fromisoformat(d.pushed_at[:10])).days <= FRESH_DAYS


def classify(d: RepoDetails, today: date, denylist: dict, was_listed: bool) -> tuple[str, bool, bool]:
    """Return (level, featured, maintained). A plugin that was listed stays listed."""
    if d.is_fork or is_denied(d, denylist) or not is_plugin(d):
        return "ignored", False, False
    ok = not d.is_archived and d.has_readme and _fresh(d, today)
    if was_listed:
        return "listed", ok and d.stars >= FEATURED_STARS, ok
    if not ok or d.stars < LISTED_STARS:
        return "known", False, ok
    return "listed", d.stars >= FEATURED_STARS, True
