"""Sign in with Google (pluggable OpenID Connect providers), sessions and the reader's account."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel

from kop.api.common import LINK_RE, require_origin
from kop.api.oidc import OIDCError
from kop.db import SESSION_DAYS

SESSION_COOKIE = "kop_session"
OAUTH_COOKIE = "kop_oauth"
OAUTH_MAX_AGE = 600
DISPLAY_NAME_RANGE = (2, 40)
DISCOVERY = {"google": "https://accounts.google.com/.well-known/openid-configuration"}
LABELS = {"google": "Google"}

router = APIRouter()


def get_user(request: Request) -> dict | None:
    return request.app.state.db.session_user(request.cookies.get(SESSION_COOKIE))


def _signer(request: Request) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(request.app.state.settings.secret_key, salt="kop-oauth")


def _safe_return(origin: str, url: str | None) -> str:
    return url if url and (url == origin or url.startswith(origin + "/")) else origin + "/"


def _redirect_uri(request: Request, provider: str) -> str:
    return f"{request.app.state.settings.site_origin}/api/v1/auth/callback/{provider}"


def _secure(request: Request) -> bool:
    return request.app.state.settings.site_origin.startswith("https://")  # plain http only for local preview


def _set_session(request: Request, resp, token: str) -> None:
    resp.set_cookie(SESSION_COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, secure=_secure(request),
                    samesite="lax")


def _clear_session(request: Request, resp) -> None:
    resp.delete_cookie(SESSION_COOKIE, httponly=True, secure=_secure(request), samesite="lax")


def valid_display_name(name: str) -> bool:
    lo, hi = DISPLAY_NAME_RANGE
    return lo <= len(name) <= hi and not LINK_RE.search(name) and "<" not in name and ">" not in name


@router.get("/api/v1/auth/login/{provider}")
def login(provider: str, request: Request, return_to: str | None = None):
    providers = request.app.state.providers
    if provider not in providers:
        return PlainTextResponse("Unknown sign-in provider.", status_code=404)
    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    target = _safe_return(request.app.state.settings.site_origin, return_to)
    resp = RedirectResponse(providers[provider].authorize_url(state, nonce, _redirect_uri(request, provider)), status_code=302)
    resp.set_cookie(OAUTH_COOKIE, _signer(request).dumps({"p": provider, "s": state, "n": nonce, "r": target}),
                    max_age=OAUTH_MAX_AGE, httponly=True, secure=_secure(request), samesite="lax")
    return resp


@router.get("/api/v1/auth/callback/{provider}")
def callback(provider: str, request: Request, code: str | None = None, state: str | None = None, error: str | None = None):
    st = request.app.state
    if provider not in st.providers:
        return PlainTextResponse("Unknown sign-in provider.", status_code=404)
    try:
        data = _signer(request).loads(request.cookies.get(OAUTH_COOKIE, ""), max_age=OAUTH_MAX_AGE)
    except BadSignature:
        return PlainTextResponse("Sign-in expired. Please try again.", status_code=400)
    if data.get("p") != provider or not state or not secrets.compare_digest(data.get("s", ""), state):
        return PlainTextResponse("Sign-in check failed. Please try again.", status_code=400)
    resp = RedirectResponse(_safe_return(st.settings.site_origin, data.get("r")), status_code=302)
    resp.delete_cookie(OAUTH_COOKIE, httponly=True, secure=_secure(request), samesite="lax")
    if error or not code:
        return resp  # the reader cancelled at the provider
    try:
        sub = st.providers[provider].exchange(code, data["n"], _redirect_uri(request, provider))
    except OIDCError:
        return PlainTextResponse("Sign-in failed. Please try again.", status_code=400)
    uid, created = st.db.upsert_user(provider, sub)
    if created:
        st.db.set_display_name(uid, f"Reader {secrets.randbelow(9000) + 1000}")
    _set_session(request, resp, st.db.new_session(uid))
    return resp


@router.post("/api/v1/auth/logout")
def logout(request: Request):
    require_origin(request)
    request.app.state.db.end_session(request.cookies.get(SESSION_COOKIE))
    resp = JSONResponse({"ok": True})
    _clear_session(request, resp)
    return resp


@router.get("/api/v1/me")
def me(request: Request):
    user = get_user(request)
    return {
        "signed_in": bool(user),
        "display_name": user["display_name"] if user else None,
        "providers": [{"key": k, "label": LABELS.get(k, k)} for k in request.app.state.providers],
    }


class NameBody(BaseModel):
    display_name: str


@router.put("/api/v1/me")
def set_name(body: NameBody, request: Request):
    require_origin(request)
    user = get_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="sign in first")
    name = body.display_name.strip()
    if not valid_display_name(name):
        raise HTTPException(status_code=422, detail="display name must be 2-40 characters, with no links or < >")
    request.app.state.db.set_display_name(user["id"], name)
    return {"ok": True, "display_name": name}


@router.delete("/api/v1/me")
def delete_account(request: Request):
    require_origin(request)
    user = get_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="sign in first")
    request.app.state.db.delete_user(user["id"])
    resp = JSONResponse({"ok": True})
    _clear_session(request, resp)
    return resp
