"""The catalog and hosting rules as the API sees them, re-read when their files change."""

from __future__ import annotations

import json
from pathlib import Path

from kop.catalog import read_catalog
from kop.hosting import HostingRules
from kop.ids import IdRegistry
from kop.models import Plugin


class _Watched:
    def __init__(self, path: Path, load):
        self.path, self.load = path, load
        self._mtime: int | None = -1
        self._value = None

    def get(self):
        try:
            mtime = self.path.stat().st_mtime_ns
        except FileNotFoundError:
            mtime = None
        if mtime != self._mtime:
            self._value, self._mtime = self.load(self.path), mtime
        return self._value


def _denied(path: Path) -> set[str]:
    return {r.lower() for r in (json.loads(path.read_text()) if path.exists() else {}).get("repos", [])}


class Live:
    def __init__(self, settings):
        deny = settings.data_dir / "denylist.json"
        self._plugins = _Watched(settings.data_dir / "catalog.json",
                                 lambda p: {x.id: x for x in read_catalog(p) if x.level == "listed"
                                            and x.details.full_name.lower() not in _denied(deny)})
        self._rules = _Watched(settings.data_dir / "hosting.json", HostingRules.load)
        self._ids = _Watched(settings.data_dir / "ids.json",
                             lambda p: IdRegistry(p).old_ids() if p.exists() else {})

    def plugins(self) -> dict[str, Plugin]:
        return self._plugins.get()

    def rules(self) -> HostingRules:
        return self._rules.get()

    def old_ids(self) -> dict[str, str]:
        return self._ids.get()
