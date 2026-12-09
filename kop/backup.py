"""Daily database backup: a consistent SQLite copy, gzipped, the newest 14 kept, optionally copied off the server."""

from __future__ import annotations

import gzip
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path

from kop.config import Settings

KEEP_BACKUPS = 14


def backup(settings: Settings, now: datetime, run=subprocess.run) -> Path:
    settings.backups_dir.mkdir(parents=True, exist_ok=True)
    raw = settings.backups_dir / f"koplugins-{now.date().isoformat()}.sqlite"
    src = sqlite3.connect(str(settings.db_path))
    dst = sqlite3.connect(str(raw))
    try:
        src.backup(dst)  # consistent copy even while the API is writing
    finally:
        dst.close()
        src.close()
    target = raw.with_suffix(".sqlite.gz")
    target.write_bytes(gzip.compress(raw.read_bytes()))
    raw.unlink()
    for old in sorted(settings.backups_dir.glob("koplugins-*.sqlite.gz"))[:-KEEP_BACKUPS]:
        old.unlink()
    if settings.backup_remote:
        run(["rclone", "copy", str(target), settings.backup_remote], check=True)
        # the remote keeps the same 14 days, so deleted accounts are gone from every copy (privacy page)
        run(["rclone", "delete", "--min-age", f"{KEEP_BACKUPS + 1}d", settings.backup_remote], check=True)
    return target
