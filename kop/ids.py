"""Stable plugin ids: an id follows its repo, and old ids keep redirecting."""

from __future__ import annotations

import json
from pathlib import Path

from kop.models import RepoDetails, plugin_id


class IdRegistry:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._nodes: dict[str, dict] = json.loads(self.path.read_text() or "{}") if self.path.exists() else {}
        self.moves: dict[str, str] = {}  # old id -> new id, for ids moved since this registry was loaded

    def _taken(self, except_node: str | None = None) -> set[str]:
        """Current ids of other repos, plus every old id (an old id keeps redirecting, so it's never reused)."""
        taken = {v["id"] for k, v in self._nodes.items() if k != except_node}
        return taken | {o for v in self._nodes.values() for o in v["old"]}

    def _free(self, base: str, node_id: str) -> str:
        taken = self._taken(node_id)
        candidate, n = base, 2
        while candidate in taken:
            candidate = f"{base}-{n}"
            n += 1
        return candidate

    def id_for(self, d: RepoDetails) -> str:
        wanted = plugin_id(d.owner, d.name)
        entry = self._nodes.get(d.node_id)
        if entry is None:
            entry = self._nodes[d.node_id] = {"id": self._free(wanted, d.node_id), "base": wanted, "old": []}
        elif entry.get("base", entry["id"]) != wanted:
            mine = set(entry["old"])
            entry["old"] = []  # this repo may take back one of its own old ids
            new = self._free(wanted, d.node_id)
            entry["old"] = [o for o in mine if o != new] + [entry["id"]]
            self.moves[entry["id"]] = new
            entry["id"], entry["base"] = new, wanted
        return entry["id"]

    def old_ids(self) -> dict[str, str]:
        return {old: v["id"] for v in self._nodes.values() for old in v["old"]}

    def save(self) -> None:
        self.path.write_text(json.dumps(self._nodes, indent=1, sort_keys=True) + "\n")
