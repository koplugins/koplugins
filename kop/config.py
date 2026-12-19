"""Settings for every command and the API, read from the environment."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Settings:
    repo_dir: Path
    var_dir: Path
    github_token: str = ""
    secret_key: str = "dev-secret"
    ip_salt: str = "dev-salt"
    site_origin: str = "https://koplugins.com"
    google_client_id: str = ""
    google_client_secret: str = ""
    ga_id: str = ""
    ahrefs_key: str = ""
    indexnow_key: str = ""
    hc_crawl: str = ""
    hc_releases: str = ""
    hc_update: str = ""
    hc_backup: str = ""
    backup_remote: str = ""

    @property
    def db_path(self) -> Path:
        return self.var_dir / "koplugins.sqlite"

    @property
    def files_dir(self) -> Path:
        return self.var_dir / "files"

    @property
    def site_dir(self) -> Path:
        return self.var_dir / "site"

    @property
    def cache_dir(self) -> Path:
        return self.var_dir / "cache"

    @property
    def backups_dir(self) -> Path:
        return self.var_dir / "backups"

    @property
    def data_dir(self) -> Path:
        return self.repo_dir / "data"

    @property
    def content_dir(self) -> Path:
        return self.repo_dir / "content"

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ
        repo = Path(e.get("REPO_DIR") or ".")
        return cls(
            repo_dir=repo,
            var_dir=Path(e.get("VAR_DIR") or repo / "var"),
            github_token=e.get("GITHUB_TOKEN", ""),
            secret_key=e.get("SECRET_KEY") or "dev-secret",
            ip_salt=e.get("IP_SALT") or "dev-salt",
            site_origin=e.get("SITE_ORIGIN") or "https://koplugins.com",
            google_client_id=e.get("GOOGLE_CLIENT_ID", ""),
            google_client_secret=e.get("GOOGLE_CLIENT_SECRET", ""),
            ga_id=e.get("GA_MEASUREMENT_ID", ""),
            ahrefs_key=e.get("AHREFS_ANALYTICS_KEY", ""),
            indexnow_key=e.get("INDEXNOW_KEY", ""),
            hc_crawl=e.get("HC_CRAWL", ""),
            hc_releases=e.get("HC_RELEASES", ""),
            hc_update=e.get("HC_UPDATE", ""),
            hc_backup=e.get("HC_BACKUP", ""),
            backup_remote=e.get("BACKUP_REMOTE", ""),
        )
