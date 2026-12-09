"""Turn crawled repos into the internal catalog (data/catalog.json)."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from datetime import date, datetime
from pathlib import Path

from kop.categories import guess_category
from kop.ids import IdRegistry
from kop.levels import classify
from kop.models import Plugin, Release, RepoDetails

CREDIT = "Discovery rule adapted from appstore.koplugin by omer-faruq."
CREDIT_URL = "https://github.com/omer-faruq/appstore.koplugin"


def build_catalog(
    repos: list[RepoDetails],
    today: date,
    denylist: dict,
    ids: IdRegistry,
    meta: dict,
    previous: list[Plugin],
) -> list[Plugin]:
    was_listed = {p.details.node_id for p in previous if p.level == "listed"}
    seen: set[str] = set()
    denied = {r.lower() for r in denylist.get("repos", [])}
    out: list[Plugin] = []
    for d in repos:
        level, featured, maintained = classify(d, today, denylist, d.node_id in was_listed)
        if level == "ignored":
            continue
        seen.add(d.node_id)
        pid = ids.id_for(d)
        out.append(Plugin(id=pid, details=d, level=level, featured=featured, maintained=maintained,
                          category=(meta.get(pid) or {}).get("category") or guess_category(d)))
    for p in previous:
        if p.details.full_name.lower() in denied:
            continue  # the piracy denylist removes a plugin everywhere, even one that had a page
        if p.level == "listed" and p.details.node_id not in seen:
            out.append(replace(p, featured=False, maintained=False))
    return out


def plugin_from_dict(p: dict) -> Plugin:
    d = dict(p["details"])
    rel = d.pop("latest_release", None)
    details = RepoDetails(**d, latest_release=Release(**rel) if rel else None)
    return Plugin(id=p["id"], details=details, level=p["level"], featured=p["featured"],
                  maintained=p["maintained"], category=p["category"])


def write_catalog(path: str | Path, plugins: list[Plugin], now: datetime) -> None:
    body = {"version": 1, "generated_at": now.isoformat(), "credit": CREDIT, "credit_url": CREDIT_URL,
            "plugins": [asdict(p) for p in plugins]}
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, ensure_ascii=False, indent=1) + "\n")
    tmp.replace(path)


def read_catalog(path: str | Path) -> list[Plugin]:
    path = Path(path)
    if not path.exists():
        return []
    return [plugin_from_dict(p) for p in json.loads(path.read_text()).get("plugins", [])]
