"""Lists and JSON files derived from the catalog: home rows, the public catalog, known plugins."""

from __future__ import annotations

from datetime import datetime

from kop.catalog import CREDIT, CREDIT_URL
from kop.content import Content, indexable, is_latin
from kop.db import Rating
from kop.hosting import HostingRules
from kop.i18n import LANGS, SITE
from kop.models import Plugin

TOP_RATED_MIN_REVIEWS = 3
MIN_DOWNLOADS_FOR_RANKING = 500
ROW_SIZE = 8


def pick_name(content: Content, plugin: Plugin) -> str:
    return content.names.get(plugin.id) or plugin.name


def pick_tagline(content: Content, plugin: Plugin, lang: str, include_drafts: bool = False) -> str:
    """Our own line in this language; English may fall back to GitHub's text if it is English. Never another language."""
    if indexable(content, "plugin", plugin.id, lang, include_drafts):
        line = (content.plugin(plugin.id, lang) or {}).get("tagline")
        if line:
            return line
    ours = content.taglines.get(lang, {})
    if plugin.id in ours:
        return ours[plugin.id]  # "" means: we chose to show no line, so don't fall back to GitHub's text
    desc = plugin.details.description or ""
    return desc.strip() if lang == "en" and is_latin(desc) else ""


def pick_feedback(content: Content, plugin_id: str, lang: str) -> list[dict]:
    """Readers' feedback points in this language, with their English sources; [] unless fully translated."""
    points = content.feedback.get("en", {}).get(plugin_id) or []
    if lang == "en" or not points:
        return [dict(pt) for pt in points]
    texts = content.feedback.get(lang, {}).get(plugin_id) or []
    if len(texts) != len(points):
        return []
    return [{**pt, "text": text} for pt, text in zip(points, texts)]


def home_rows(plugins: list[Plugin], ratings: dict[str, Rating], downloads: dict[str, int],
              not_on_home: set[str] = frozenset()) -> dict[str, list[Plugin]]:
    plugins = [p for p in plugins if p.id not in not_on_home]
    if sum(downloads.values()) >= MIN_DOWNLOADS_FOR_RANKING:
        popular = sorted(plugins, key=lambda p: (-downloads.get(p.id, 0), -p.details.stars, p.id))
    else:
        popular = sorted(plugins, key=lambda p: (-p.details.stars, p.id))
    rated = [p for p in plugins if p.id in ratings and ratings[p.id].count >= TOP_RATED_MIN_REVIEWS]
    rated.sort(key=lambda p: (-ratings[p.id].avg, -ratings[p.id].count, p.id))
    first = "most_downloaded" if sum(downloads.values()) >= MIN_DOWNLOADS_FOR_RANKING else "popular"
    return {
        first: popular[:ROW_SIZE],
        "top_rated": rated[:ROW_SIZE],
        "recently_updated": sorted(plugins, key=lambda p: p.details.pushed_at, reverse=True)[:ROW_SIZE],
        "new": sorted(plugins, key=lambda p: p.details.created_at, reverse=True)[:ROW_SIZE],
    }


def public_catalog(plugins: list[Plugin], builds: dict[str, list[dict]], ratings: dict[str, Rating],
                   downloads: dict[str, int], rules: HostingRules, content: Content, now: datetime) -> dict:
    rows = []
    for p in plugins:
        served = rules.served_version(p)
        build = next((b for b in builds.get(p.id, []) if b["version"] == served), None)
        en_doc = (content.plugin(p.id, "en") or {}) if indexable(content, "plugin", p.id, "en") else {}
        desc = {lang: pick_tagline(content, p, lang) for lang in LANGS}
        rating = ratings.get(p.id)
        rows.append({
            "id": p.id, "name": pick_name(content, p), "author": p.details.owner, "category": p.category,
            "description": {k: v for k, v in desc.items() if v},
            "folder": build["folder"] if build else p.folder, "version": served,
            "sha256": build["sha256"] if build else None, "size": build["size"] if build else None,
            "download_url": f"/download/{p.id}/{served}", "hosted": rules.mode(p) in ("prepared", "on_demand"),
            "github_url": p.details.url, "license": p.details.license,
            "works_on": en_doc.get("works_on") or "any", "koreader_min": en_doc.get("koreader_min"),
            "rating": {"avg": rating.avg, "count": rating.count} if rating else {"avg": None, "count": 0},
            "downloads": downloads.get(p.id, 0), "updated": p.details.pushed_at[:10],
            "maintained": p.maintained, "page_url": SITE + p.path(),
        })
    return {"version": 1, "generated_at": now.isoformat(), "credit": CREDIT, "credit_url": CREDIT_URL,
            "base_url": SITE, "plugins": rows}


def public_known(plugins: list[Plugin]) -> dict:
    return {"plugins": [{"id": p.id, "name": p.name, "repo": p.details.full_name, "stars": p.details.stars}
                        for p in plugins]}
