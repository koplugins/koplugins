"""Local preview: build the site with drafts and serve it together with the API on 127.0.0.1."""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from kop.api.app import create_app
from kop.config import Settings
from kop.site.build import build_site


class DevProvider:
    """Signs in as one local test reader without leaving the site. Enabled only with KOP_DEV_FAKE_LOGIN=1."""

    def authorize_url(self, state: str, nonce: str, redirect_uri: str) -> str:
        return f"{redirect_uri}?code=dev&state={state}"

    def exchange(self, code: str, nonce: str, redirect_uri: str) -> str:
        return "dev-user"


def mount_static(app: FastAPI, site_dir: Path, files_dir: Path) -> None:
    files_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/files", StaticFiles(directory=files_dir), name="files")
    root = site_dir.resolve()
    # The preview is rebuilt on every start; without this, browsers may keep showing a page from an older build.
    fresh = {"Cache-Control": "no-cache"}

    def serve(path: str):
        for candidate in (root / path, root / f"{path}.html", root / path / "index.html"):
            c = candidate.resolve()
            if c.is_file() and c.is_relative_to(root):
                return FileResponse(c, headers=fresh)
        not_found = root / "404.html"
        return HTMLResponse(not_found.read_text() if not_found.exists() else "Not found", status_code=404, headers=fresh)

    app.add_api_route("/{path:path}", serve, methods=["GET"], include_in_schema=False)


def dev_app(settings: Settings, port: int = 8000) -> FastAPI:
    s = replace(settings, site_origin=f"http://127.0.0.1:{port}")
    out = s.var_dir / "dev-site"
    build_site(s, out, datetime.now(timezone.utc), include_drafts=True)
    providers = {}
    if s.google_client_id and s.google_client_secret:
        from kop.api.auth import DISCOVERY
        from kop.api.oidc import OIDCProviderClient
        providers["google"] = OIDCProviderClient(DISCOVERY["google"], s.google_client_id, s.google_client_secret)
    if os.environ.get("KOP_DEV_FAKE_LOGIN") == "1":
        providers["dev"] = DevProvider()
    app = create_app(s, providers=providers)
    mount_static(app, out, s.files_dir)
    return app


def dev(settings: Settings, port: int = 8000) -> None:
    import uvicorn

    print(f"koplugins preview on http://127.0.0.1:{port}")
    uvicorn.run(dev_app(settings, port), host="127.0.0.1", port=port)
