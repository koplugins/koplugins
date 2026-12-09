"""The update cycle: pull, build into a fresh folder, check, switch live atomically, tell IndexNow."""

from __future__ import annotations

import json
import logging
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from kop.config import Settings
from kop.i18n import SITE
from kop.site.build import build_site
from kop.site.check import check_site

log = logging.getLogger("kop.deploy")

KEEP_BUILDS = 3
INDEXNOW_URL = "https://api.indexnow.org/indexnow"


@dataclass
class UpdateResult:
    switched: bool
    problems: list[str] = field(default_factory=list)
    submitted: list[str] = field(default_factory=list)


def _indexable(site: Path) -> set[str]:
    p = site / "indexable.json"
    if not p.exists():
        return set()
    return {u for urls in json.loads(p.read_text()).values() for u in urls}


def indexnow_submit(http, key: str, urls: list[str]) -> None:
    host = SITE.split("://", 1)[1]
    for i in range(0, len(urls), 10000):
        http.post(INDEXNOW_URL, json={"host": host, "key": key, "keyLocation": f"{SITE}/{key}.txt",
                                      "urlList": urls[i : i + 10000]}, timeout=30)


def update(settings: Settings, now: datetime, http, git) -> UpdateResult:
    git.pull()
    site_dir = settings.site_dir
    site_dir.mkdir(parents=True, exist_ok=True)
    build = site_dir / f"build-{now.strftime('%Y%m%d%H%M%S')}"
    build_site(settings, build, now)
    problems = check_site(build)
    if problems:
        shutil.rmtree(build)
        return UpdateResult(False, problems)

    current = site_dir / "current"
    before = _indexable(current) if current.exists() else set()
    tmp = site_dir / "current.tmp"
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    tmp.symlink_to(build.name)
    os.replace(tmp, current)

    live = current.resolve().name
    for old in sorted(site_dir.glob("build-*"))[:-KEEP_BUILDS]:
        if old.name != live:
            shutil.rmtree(old)

    new = sorted(_indexable(build) - before)
    submitted: list[str] = []
    if settings.indexnow_key and new:
        try:
            indexnow_submit(http, settings.indexnow_key, new)
            submitted = new
        except Exception as e:  # search engines learn about pages from the sitemap anyway
            log.warning("IndexNow submit failed: %s", e)
    return UpdateResult(True, [], submitted)
