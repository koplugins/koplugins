"""Reviews: one per signed-in reader per plugin, 1-5 stars plus optional text."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from kop.api.auth import get_user
from kop.api.common import LINK_RE, client_ip, ip_hash, raise_if_moved, require_origin
from kop.i18n import LANGS

MAX_REVIEW_CHARS = 2000
REVIEW_LIMITS = {"account": (30, 3600), "ip": (120, 3600)}

router = APIRouter()


class ReviewBody(BaseModel):
    stars: int = Field(ge=1, le=5)
    text: str = Field(default="", max_length=MAX_REVIEW_CHARS)
    lang: str = "en"


def _plugin(request: Request, owner: str, name: str):
    plugin = request.app.state.live.plugins().get(f"{owner}/{name}")
    if plugin is None:
        raise_if_moved(request, f"{owner}/{name}")
    if plugin is None or request.app.state.live.rules().mode(plugin) == "hidden":
        raise HTTPException(status_code=404, detail="no such plugin")
    return plugin


def _public(r: dict) -> dict:
    return {k: r[k] for k in ("id", "display_name", "stars", "text", "lang", "version", "created_at", "updated_at", "reply")}


@router.get("/api/v1/plugin/{owner}/{name}/reviews")
def reviews(owner: str, name: str, request: Request, lang: str = "en"):
    plugin = _plugin(request, owner, name)
    db = request.app.state.db
    rows = db.reviews_for(plugin.id)
    rows.sort(key=lambda r: r["lang"] != lang)  # stable: newest first within each group
    rating = db.ratings().get(plugin.id)
    user = get_user(request)
    mine = db.my_review(user["id"], plugin.id) if user else None
    return {
        "rating": asdict(rating) if rating else {"avg": 0.0, "count": 0, "dist": [0, 0, 0, 0, 0]},
        "reviews": [_public(r) for r in rows],
        "mine": _public(mine) if mine else None,
    }


def _signed_in_writer(request: Request) -> dict:
    require_origin(request)
    user = get_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="sign in first")
    st = request.app.state
    acct, ip = REVIEW_LIMITS["account"], REVIEW_LIMITS["ip"]
    ip_key = ip_hash(st.settings.ip_salt, "rate", client_ip(request))
    if not st.limiter.allow(f"rev-u{user['id']}", *acct) or not st.limiter.allow(f"rev-ip{ip_key}", *ip):
        raise HTTPException(status_code=429, detail="too many reviews; try again later")
    return user


@router.put("/api/v1/plugin/{owner}/{name}/review")
def put_review(owner: str, name: str, body: ReviewBody, request: Request):
    user = _signed_in_writer(request)
    plugin = _plugin(request, owner, name)
    text = body.text.strip()
    if LINK_RE.search(text):
        raise HTTPException(status_code=422, detail="links are not allowed in reviews")
    if body.lang not in LANGS:
        raise HTTPException(status_code=422, detail="unknown language")
    st = request.app.state
    st.db.put_review(user["id"], plugin.id, body.stars, text, body.lang, st.live.rules().served_version(plugin))
    return {"ok": True}


@router.delete("/api/v1/plugin/{owner}/{name}/review")
def delete_review(owner: str, name: str, request: Request):
    user = _signed_in_writer(request)
    plugin = _plugin(request, owner, name)
    request.app.state.db.delete_review(user["id"], plugin.id)
    return {"ok": True}
