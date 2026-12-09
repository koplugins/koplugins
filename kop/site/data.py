"""Lists and JSON files derived from the catalog: home rows, the public catalog, known plugins."""

from __future__ import annotations

from datetime import datetime

from kop.catalog import CREDIT, CREDIT_URL
from kop.content import Content, indexable
from kop.db import Rating
from kop.hosting import HostingRules
from kop.i18n import LANGS, SITE
from kop.models import Plugin

TOP_RATED_MIN_REVIEWS = 3
MIN_DOWNLOADS_FOR_RANKING = 500
ROW_SIZE = 8


def home_rows(plugins: list[Plugin], ratings: dict[str, Rating], downloads: dict[str, int]) -> dict[str, list[Plugin]]:
    if sum(downloads.values()) >= MIN_DOWNLOADS_FOR_RANKING:
        popular = sorted(plugins, key=lambda p: (-downloads.get(p.id, 0), -p.details.stars, p.id))
    else:
        popular = sorted(plugins, key=lambda p: (-p.details.stars, p.id))
    rated = [p for p in plugins if p.id in ratings and ratings[p.id].count >= TOP_RATED_MIN_REVIEWS]
    rated.sort(key=lambda p: (-ratings[p.id].avg, -ratings[p.id].count, p.id))
    return {
        "most_downloaded": popular[:ROW_SIZE],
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
        desc = {}
        for lang in LANGS:
            if indexable(content, "plugin", p.id, lang):
                desc[lang] = content.plugin(p.id, lang).get("tagline")
        if not desc.get("en") and p.details.description:
            desc["en"] = p.details.description
        rating = ratings.get(p.id)
        rows.append({
            "id": p.id, "name": p.name, "author": p.details.owner, "category": p.category,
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
