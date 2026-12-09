"""Plugin zips on disk: files_dir/<owner>/<name>/<filename>, served at /files/..."""

from __future__ import annotations

import os
from pathlib import Path

from kop.packaging import Package


class FileStore:
    def __init__(self, files_dir: str | Path):
        self.files_dir = Path(files_dir)

    def path_for(self, plugin_id: str, filename: str) -> Path:
        return self.files_dir / plugin_id / filename

    def url_for(self, plugin_id: str, filename: str) -> str:
        return f"/files/{plugin_id}/{filename}"

    def save(self, plugin_id: str, pkg: Package) -> Path:
        target = self.path_for(plugin_id, pkg.filename)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + f".{os.getpid()}.tmp")
        tmp.write_bytes(pkg.data)
        tmp.replace(target)
        return target

    def remove(self, plugin_id: str, filename: str) -> None:
        self.path_for(plugin_id, filename).unlink(missing_ok=True)
