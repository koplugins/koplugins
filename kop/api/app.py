"""The koplugins API: downloads, sign-in, reviews and plugin details.

Run with: uvicorn --factory kop.api.app:app_from_env --host 127.0.0.1 --port 8081 --workers 1
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse

from kop.api import auth, downloads, plugins, reviews
from kop.api.common import Moved, RateLimiter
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
    st.builds = downloads.BuildTracker()
    if gh is None:
        import httpx

        from kop.github import API, GitHubClient
        # Page views wait on these calls: fail fast and fall back to cached copies rather than queue up.
        gh = GitHubClient(settings.github_token, http=httpx.Client(base_url=API, timeout=5), retries=1)
    st.gh = gh
    if builder is None:
        from kop.prepare import build_one

        def builder(plugin: Plugin) -> dict:
            return build_one(plugin, st.gh, st.store, st.db, st.live.rules(), datetime.now(timezone.utc))
    st.builder = builder
    if providers is None:
        from kop.api.oidc import OIDCProviderClient
        providers = {}
        if settings.google_client_id and settings.google_client_secret:
            providers["google"] = OIDCProviderClient(auth.DISCOVERY["google"], settings.google_client_id,
                                                     settings.google_client_secret)
    st.providers = providers
    @app.exception_handler(Moved)
    async def moved(request: Request, exc: Moved):
        return RedirectResponse(exc.url, status_code=301)

    app.include_router(downloads.router)
    app.include_router(auth.router)
    app.include_router(reviews.router)
    app.include_router(plugins.router)
    return app


def app_from_env() -> FastAPI:
    return create_app(Settings.from_env())
