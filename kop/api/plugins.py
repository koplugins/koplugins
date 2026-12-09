"""Plugin details, README and release notes for the plugin page (and later the koplugins app)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from kop.api.common import raise_if_moved
from fastapi.responses import JSONResponse

from kop.cache import FileCache
from kop.github import GitHubError
from kop.readme import render_markdown

README_TTL = 86400

router = APIRouter()


def _plugin(request: Request, owner: str, name: str):
    plugin = request.app.state.live.plugins().get(f"{owner}/{name}")
    if plugin is None:
        raise_if_moved(request, f"{owner}/{name}")
    if plugin is None or request.app.state.live.rules().mode(plugin) == "hidden":
        raise HTTPException(status_code=404, detail="no such plugin")
    return plugin


def _cache(request: Request) -> FileCache:
    return FileCache(request.app.state.settings.cache_dir, README_TTL)


@router.get("/api/v1/plugin/{owner}/{name}")
def details(owner: str, name: str, request: Request):
    st = request.app.state
    p = _plugin(request, owner, name)
    rules = st.live.rules()
    builds = st.db.builds_for(p.id)
    rating = st.db.ratings().get(p.id)
    return {
        "id": p.id,
        "name": p.name,
        "author": p.details.owner,
        "category": p.category,
        "license": p.details.license,
        "folder": builds[0]["folder"] if builds else p.folder,
        "version": rules.served_version(p),
        "mode": rules.mode(p),
        "versions": [{"version": b["version"], "date": b["built_at"][:10], "sha256": b["sha256"], "size": b["size"],
                      "download_url": f"/download/{p.id}/{b['version']}"} for b in builds],
        "rating": {"avg": rating.avg, "count": rating.count} if rating else None,
        "downloads": st.db.download_totals().get(p.id, 0),
        "github_url": p.details.url,
        "page_url": st.settings.site_origin + p.path(),
    }


@router.get("/api/v1/plugin/{owner}/{name}/readme")
def readme(owner: str, name: str, request: Request):
    p = _plugin(request, owner, name)
    cache, key = _cache(request), f"readme:{p.id}:{p.details.head_oid}"
    hit = cache.get(key)
    if hit is not None:
        return hit
    d = p.details
    try:
        md = request.app.state.gh.readme(d.owner, d.name)
    except GitHubError:
        stale = cache.get(key, allow_stale=True)
        return stale if stale is not None else JSONResponse({"error": "github"}, status_code=502)
    value = {"html": render_markdown(md or "", d.owner, d.name, d.default_branch)}
    cache.set(key, value)
    return value


@router.get("/api/v1/plugin/{owner}/{name}/changes")
def changes(owner: str, name: str, request: Request):
    p = _plugin(request, owner, name)
    cache, key = _cache(request), f"changes:{p.id}:{p.version}"
    hit = cache.get(key)
    if hit is not None:
        return hit
    d = p.details
    try:
        notes = request.app.state.gh.releases(d.owner, d.name)
    except GitHubError:
        stale = cache.get(key, allow_stale=True)
        return stale if stale is not None else JSONResponse({"error": "github"}, status_code=502)
    value = {"releases": [{"tag": n.tag, "date": n.published_at[:10],
                           "html": render_markdown(n.body_md, d.owner, d.name, n.tag)} for n in notes]}
    cache.set(key, value)
    return value
