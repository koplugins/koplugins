"""Owner decisions about hosting (data/hosting.json): opt-outs, hidden plugins, pins, license checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from kop.models import Plugin

Mode = Literal["prepared", "on_demand", "github", "hidden"]
EMPTY = {"opted_out": [], "hidden": [], "pinned": {}, "license_forbids": [], "license_ok": []}


class HostingRules:
    def __init__(self, path: Path, data: dict):
        self.path = path
        self.data = {k: (dict(v) if isinstance(v, dict) else list(v)) for k, v in EMPTY.items()}
        self.data.update(data)

    @classmethod
    def load(cls, path: str | Path) -> "HostingRules":
        path = Path(path)
        return cls(path, json.loads(path.read_text()) if path.exists() else {})

    def mode(self, plugin: Plugin) -> Mode:
        if plugin.id in self.data["hidden"]:
            return "hidden"
        if plugin.id in self.data["opted_out"] or plugin.id in self.data["license_forbids"]:
            return "github"
        return "prepared" if plugin.featured else "on_demand"

    def served_version(self, plugin: Plugin) -> str:
        return self.data["pinned"].get(plugin.id) or plugin.version

    def _add(self, key: str, pid: str) -> None:
        if pid not in self.data[key]:
            self.data[key].append(pid)

    def _drop(self, key: str, pid: str) -> None:
        self.data[key] = [x for x in self.data[key] if x != pid]

    def opt_out(self, pid: str) -> None:
        self._add("opted_out", pid)

    def resume(self, pid: str) -> None:
        self._drop("opted_out", pid)

    def hide(self, pid: str) -> None:
        self._add("hidden", pid)

    def unhide(self, pid: str) -> None:
        self._drop("hidden", pid)

    def pin(self, pid: str, version: str) -> None:
        self.data["pinned"][pid] = version

    def unpin(self, pid: str) -> None:
        self.data["pinned"].pop(pid, None)

    def save(self) -> None:
        self.path.write_text(json.dumps(self.data, indent=1, sort_keys=True) + "\n")


ACTIONS = ("stop", "resume", "hide", "unhide", "pin", "unpin")


def run_hosting(settings, action: str, plugin_id: str, version: str | None, git) -> int:
    """The `kop hosting` command: change one rule, save and commit data/hosting.json."""
    from kop.db import DB

    rules = HostingRules.load(settings.data_dir / "hosting.json")
    if action == "pin":
        if not version or DB(settings.db_path).get_build(plugin_id, version) is None:
            print(f"no build of {plugin_id} {version}; only built versions can be pinned")
            return 1
        rules.pin(plugin_id, version)
    else:
        {"stop": rules.opt_out, "resume": rules.resume, "hide": rules.hide,
         "unhide": rules.unhide, "unpin": rules.unpin}[action](plugin_id)
    if action in ("stop", "hide"):
        from kop.store import FileStore
        db, store = DB(settings.db_path), FileStore(settings.files_dir)
        for b in db.builds_for(plugin_id):  # stop serving our copies at once (Cloudflare purge: see deploy/README.md)
            store.remove(plugin_id, b["filename"])
            db.remove_build(plugin_id, b["version"])
    rules.save()
    git.commit_and_push(["data/hosting.json"], f"hosting: {action} {plugin_id}" + (f" {version}" if version else ""))
    print(f"{action} {plugin_id}: done")
    return 0
