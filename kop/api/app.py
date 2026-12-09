"""The koplugins API: downloads, sign-in, reviews and plugin details.

Run with: uvicorn --factory kop.api.app:app_from_env --host 127.0.0.1 --port 8081 --workers 1
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

from fastapi import FastAPI

from kop.api import downloads
from kop.api.common import RateLimiter
from kop.api.live import Live
from kop.config import Settings
from kop.db import DB
from kop.models import Plugin
from kop.store import FileStore


def create_app(settings: Settings, *, gh=None, providers=None, builder: Callable[[Plugin], dict] | None = None) -> FastAPI:
    app = FastAPI(title="koplugins", docs_url=None, redoc_url=None, openapi_url=None)
    st = app.state
    st.settings = settings
    st.db = DB(settings.db_path)
    st.store = FileStore(settings.files_dir)
    st.live = Live(settings)
    st.limiter = RateLimiter()
    if gh is None:
        from kop.github import GitHubClient
        gh = GitHubClient(settings.github_token)
    st.gh = gh
    if builder is None:
        from kop.prepare import build_one

        def builder(plugin: Plugin) -> dict:
            return build_one(plugin, st.gh, st.store, st.db, st.live.rules(), datetime.now(timezone.utc))
    st.builder = builder
    app.include_router(downloads.router)
    return app


def app_from_env() -> FastAPI:
    return create_app(Settings.from_env())
