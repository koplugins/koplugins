"""A tiny JSON file cache with a time-to-live."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path


class FileCache:
    def __init__(self, directory: str | Path, ttl_seconds: int):
        self.dir = Path(directory)
        self.ttl = ttl_seconds

    def _path(self, key: str) -> Path:
        return self.dir / (hashlib.sha256(key.encode()).hexdigest() + ".json")

    def get(self, key: str, allow_stale: bool = False) -> dict | None:
        p = self._path(key)
        try:
            body = json.loads(p.read_text())
        except (FileNotFoundError, ValueError):
            return None
        return body["value"] if allow_stale or time.time() - body["at"] < self.ttl else None

    def set(self, key: str, value: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        p = self._path(key)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"at": time.time(), "value": value}))
        tmp.replace(p)
