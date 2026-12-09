"""Package plugin releases into ready-to-install zips: ahead of time for featured plugins, on demand for the rest."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, replace
from datetime import datetime

from kop.catalog import read_catalog, write_catalog
from kop.db import DB
from kop.hosting import HostingRules
from kop.models import Plugin
from kop.packaging import PackagingError, package
from kop.store import FileStore

log = logging.getLogger("kop.prepare")

KEEP = {"prepared": 2, "on_demand": 1}


@dataclass
class PrepareReport:
    built: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)


def _candidates(plugin: Plugin) -> list[str]:
    rel = plugin.details.latest_release
    urls = list(rel.zip_assets) if rel else []
    if plugin.upstream_url not in urls:
        urls.append(plugin.upstream_url)
    if rel and rel.zip_assets:
        d = plugin.details
        urls.append(f"https://github.com/{d.owner}/{d.name}/archive/refs/tags/{rel.tag}.zip")
    return list(dict.fromkeys(urls))


def _prune(plugin: Plugin, store: FileStore, db: DB, rules: HostingRules) -> None:
    mode = rules.mode(plugin)
    keep_n = KEEP.get(mode, 1)
    builds = db.builds_for(plugin.id)
    pinned = rules.data["pinned"].get(plugin.id)
    keep = {b["version"] for b in builds[:keep_n]} | ({pinned} if pinned else set())
    for b in builds:
        if b["version"] not in keep:
            store.remove(plugin.id, b["filename"])
            db.remove_build(plugin.id, b["version"])


def build_one(plugin: Plugin, gh, store: FileStore, db: DB, rules: HostingRules, now: datetime) -> dict:
    """Download, package, store and record the plugin's current version. Raises PackagingError if nothing works."""
    errors = []
    license_file = gh.license_file(plugin.details.owner, plugin.details.name)
    for url in _candidates(plugin):
        try:
            pkg = package(gh.download(url), plugin.folder, plugin.version, license_file)
        except Exception as e:  # a bad asset or a failed download: try the next source
            errors.append(f"{url}: {e}")
            continue
        store.save(plugin.id, pkg)
        db.add_build(plugin.id, plugin.version, pkg, now.isoformat())
        _prune(plugin, store, db, rules)
        return db.get_build(plugin.id, plugin.version)
    raise PackagingError("; ".join(errors) or "no source to package")


def prepare(plugins: list[Plugin], rules: HostingRules, gh, store: FileStore, db: DB, now: datetime) -> PrepareReport:
    report = PrepareReport()
    for p in plugins:
        if p.level != "listed" or rules.mode(p) != "prepared":
            continue
        if db.get_build(p.id, rules.served_version(p)):
            continue
        try:
            build_one(p, gh, store, db, rules, now)
            report.built.append(p.id)
        except Exception as e:
            log.warning("could not package %s: %s", p.id, e)
            report.failed[p.id] = str(e)[:500]
    return report


def refresh_featured(settings, gh) -> list[Plugin]:
    """Re-read featured plugins' latest releases (it can also run between crawls). No-release plugins keep their crawl version."""
    path = settings.data_dir / "catalog.json"
    plugins = read_catalog(path)
    fresh = {d.node_id: d for d in gh.details([p.details.node_id for p in plugins if p.featured])}
    out = []
    for p in plugins:
        d = fresh.get(p.details.node_id)
        if d is not None and d.latest_release is not None:
            p = replace(p, details=replace(p.details, latest_release=d.latest_release))
        out.append(p)
    generated = json.loads(path.read_text()).get("generated_at") if path.exists() else None
    write_catalog(path, out, datetime.fromisoformat(generated) if generated else datetime.now())
    return out


def run_releases(settings, gh, git, store: FileStore, db: DB, now: datetime) -> PrepareReport:
    """The weekly releases job (after the crawl): package new releases of featured plugins, commit the catalog."""
    git.pull()
    plugins = refresh_featured(settings, gh)
    report = prepare(plugins, HostingRules.load(settings.data_dir / "hosting.json"), gh, store, db, now)
    git.commit_and_push(["data/catalog.json"], f"data: new releases {now.date().isoformat()}")
    return report
