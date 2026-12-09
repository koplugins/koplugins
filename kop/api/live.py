"""The catalog and hosting rules as the API sees them, re-read when their files change."""

from __future__ import annotations

import json
from pathlib import Path

from kop.catalog import read_catalog
from kop.hosting import HostingRules
from kop.ids import IdRegistry
from kop.models import Plugin


class _Watched:
    """A value loaded from files, reloaded when any of them changes."""

    def __init__(self, paths: list[Path], load):
        self.paths, self.load = paths, load
        self._stamp: tuple | None = None
        self._value = None

    def get(self):
        stamp = tuple(p.stat().st_mtime_ns if p.exists() else None for p in self.paths)
        if stamp != self._stamp:
            self._value, self._stamp = self.load(*self.paths), stamp
        return self._value


def _denied(path: Path) -> set[str]:
    return {r.lower() for r in (json.loads(path.read_text()) if path.exists() else {}).get("repos", [])}


class Live:
    def __init__(self, settings):
        def plugins(catalog: Path, deny: Path) -> dict[str, Plugin]:
            denied = _denied(deny)
            return {x.id: x for x in read_catalog(catalog)
                    if x.level == "listed" and x.details.full_name.lower() not in denied}

        self._plugins = _Watched([settings.data_dir / "catalog.json", settings.data_dir / "denylist.json"], plugins)
        self._rules = _Watched([settings.data_dir / "hosting.json"], HostingRules.load)
        self._ids = _Watched([settings.data_dir / "ids.json"], lambda p: IdRegistry(p).old_ids() if p.exists() else {})

    def plugins(self) -> dict[str, Plugin]:
        return self._plugins.get()

    def rules(self) -> HostingRules:
        return self._rules.get()

    def old_ids(self) -> dict[str, str]:
        return self._ids.get()
