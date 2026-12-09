import io
import stat
import zipfile
from dataclasses import replace
from datetime import date, datetime, timezone

from kop.models import FEATURED_STARS, Plugin, Release, RepoDetails, plugin_id

TODAY = date(2026, 12, 9)
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
DENY = {"repos": ["ZlibraryKO/zlibrary.koplugin"], "domains": ["z-lib.org"]}

BASE = RepoDetails(
    node_id="R_1", owner="alice", name="simpleui.koplugin", url="https://github.com/alice/simpleui.koplugin",
    description="A simpler home screen", stars=12, pushed_at="2026-12-01T10:00:00Z", created_at="2025-01-01T00:00:00Z",
    is_fork=False, is_archived=False, has_readme=True, plugin_dirs=[], has_meta_lua=True, default_branch="main",
    license="MIT", topics=["koreader-plugin"],
    latest_release=Release("v1.0", "2026-11-30T00:00:00Z",
                           ["https://github.com/alice/simpleui.koplugin/releases/download/v1.0/simpleui.koplugin.zip"]),
    head_oid="abc1234def", head_date="2026-12-01T10:00:00Z", discovered_by=["topic", "name"],
)


def make_repo(**overrides) -> RepoDetails:
    if "name" in overrides and "url" not in overrides:
        owner = overrides.get("owner", BASE.owner)
        overrides["url"] = f"https://github.com/{owner}/{overrides['name']}"
    return replace(BASE, **overrides)


def make_plugin(**repo_overrides) -> Plugin:
    d = make_repo(**repo_overrides)
    return Plugin(id=plugin_id(d.owner, d.name), details=d, level="listed",
                  featured=d.stars >= FEATURED_STARS, maintained=True, category="interface")


def zip_bytes(files: dict, symlinks: dict | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(name, content.encode() if isinstance(content, str) else content)
        for name, target in (symlinks or {}).items():
            info = zipfile.ZipInfo(name)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(info, target)
    return buf.getvalue()


def seed_catalog(settings, plugins=None, n_listed: int = 0) -> list:
    """Write data/catalog.json with the given plugins, or n listed plugins N0..N(n-1)."""
    from kop.catalog import write_catalog

    if plugins is None:
        plugins = [make_plugin(node_id=f"N{i}", name=f"p{i}.koplugin") for i in range(n_listed)]
    write_catalog(settings.data_dir / "catalog.json", plugins, NOW)
    return plugins


class FakeGit:
    def __init__(self):
        self.pulled = False
        self.committed: list[list[str]] = []

    def pull(self):
        self.pulled = True

    def commit_and_push(self, paths, message):
        self.committed.append(list(paths))
