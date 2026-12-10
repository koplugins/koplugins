"""When a repo is renamed or transferred its plugin id moves; move everything stored under the old id with it."""

from __future__ import annotations

import json
from pathlib import Path

from kop.db import DB
from kop.hosting import HostingRules


def _move_dir(src: Path, dst: Path) -> bool:
    if not src.exists() or dst.exists():
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    src.rename(dst)
    return True


def remap_meta(meta: dict, moves: dict[str, str]) -> dict:
    return {moves.get(k, k): v for k, v in meta.items()}


def _remap_content_json(path: Path, moves: dict[str, str]) -> bool:
    """Rename plugin-id keys (and the off-home list) in one content JSON file, keeping key order."""
    if not path.exists():
        return False
    data = json.loads(path.read_text() or "{}")
    new = remap_meta(data, moves)
    if isinstance(new.get("not_on_home"), list):
        new["not_on_home"] = [moves.get(x, x) for x in new["not_on_home"]]
    if new == data and list(new) == list(data):
        return False
    path.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n")
    return True


def migrate_ids(settings, moves: dict[str, str]) -> list[str]:
    """Apply id moves to the database, plugin files, content docs and data files. Returns repo paths to commit."""
    if not moves:
        return []
    changed: set[str] = set()
    db = DB(settings.db_path)
    for old, new in moves.items():
        db.rename_plugin(old, new)
        _move_dir(settings.files_dir / old, settings.files_dir / new)
        dst = settings.content_dir / "plugins" / new
        if _move_dir(settings.content_dir / "plugins" / old, dst):
            for doc_path in dst.glob("*.json"):
                doc = json.loads(doc_path.read_text())
                doc["id"] = new
                doc_path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
            changed.add("content")

    c = settings.content_dir
    id_keyed = [c / "names.json", c / "home.json", *sorted(c.glob("taglines/*.json")), *sorted(c.glob("feedback/*.json"))]
    if any([_remap_content_json(p, moves) for p in id_keyed]):
        changed.add("content")

    hosting_path = settings.data_dir / "hosting.json"
    rules = HostingRules.load(hosting_path)
    for key in ("opted_out", "hidden", "license_forbids", "license_ok"):
        rules.data[key] = [moves.get(x, x) for x in rules.data[key]]
    rules.data["pinned"] = {moves.get(k, k): v for k, v in rules.data["pinned"].items()}
    rules.save()
    changed.add("data/hosting.json")

    meta_path = settings.data_dir / "meta.json"
    if meta_path.exists():
        meta_path.write_text(json.dumps(remap_meta(json.loads(meta_path.read_text()), moves), indent=1, sort_keys=True) + "\n")
        changed.add("data/meta.json")

    notices_path = settings.data_dir / "notices.json"
    if notices_path.exists():
        data = json.loads(notices_path.read_text())
        data["sent"] = [moves.get(x, x) for x in data.get("sent", [])]
        notices_path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
        changed.add("data/notices.json")
    return sorted(changed)
