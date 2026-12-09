"""The weekly crawl: discover plugins on GitHub and rewrite data/catalog.json."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from kop.catalog import build_catalog, read_catalog, write_catalog
from kop.config import Settings
from kop.ids import IdRegistry
from kop.migrate import migrate_ids, remap_meta

log = logging.getLogger("kop.crawl")

MAX_DROP = 0.20  # abort if maintained listed plugins fall by more than this versus the last catalog


@dataclass
class CrawlResult:
    listed: int = 0
    featured: int = 0
    known: int = 0
    new_ids: list[str] = field(default_factory=list)
    aborted: str | None = None


def _read_json(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def run_crawl(settings: Settings, gh, now: datetime, git) -> CrawlResult:
    data = settings.data_dir
    git.pull()
    previous = read_catalog(data / "catalog.json")
    ids = IdRegistry(data / "ids.json")
    repos = gh.discover()
    for d in repos:  # assign ids first, so renames are known before category overrides are looked up
        ids.id_for(d)
    plugins = build_catalog(repos, now.date(), _read_json(data / "denylist.json", {}), ids,
                            remap_meta(_read_json(data / "meta.json", {}), ids.moves), previous)

    listed = [p for p in plugins if p.level == "listed"]
    res = CrawlResult(listed=len(listed), featured=sum(p.featured for p in plugins),
                      known=sum(p.level == "known" for p in plugins))
    prev_active = sum(p.level == "listed" and p.maintained for p in previous)
    now_active = sum(p.maintained for p in listed)
    if prev_active and now_active < prev_active * (1 - MAX_DROP):
        res.aborted = f"maintained listed plugins fell from {prev_active} to {now_active}; nothing written"
        return res

    prev_ids = {p.id for p in previous if p.level == "listed"}
    res.new_ids = [p.id for p in listed if p.id not in prev_ids]
    moved = migrate_ids(settings, ids.moves)
    write_catalog(data / "catalog.json", plugins, now)
    ids.save()
    git.commit_and_push(["data/catalog.json", "data/ids.json", *moved], f"data: catalog {now.date().isoformat()}")
    return res
