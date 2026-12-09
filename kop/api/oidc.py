"""A small OpenID Connect client: build the login URL, swap the code, verify the ID token."""

from __future__ import annotations

from typing import Protocol
from urllib.parse import urlencode

import httpx
from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet


class OIDCError(Exception):
    pass


class OIDCProvider(Protocol):
    def authorize_url(self, state: str, nonce: str, redirect_uri: str) -> str: ...

    def exchange(self, code: str, nonce: str, redirect_uri: str) -> str: ...


class OIDCProviderClient:
    def __init__(self, discovery_url: str, client_id: str, client_secret: str, http: httpx.Client | None = None):
        self.discovery_url = discovery_url
        self.client_id = client_id
        self.client_secret = client_secret
        self.http = http or httpx.Client(timeout=10)
        self._meta: dict | None = None

    def _metadata(self) -> dict:
        if self._meta is None:
            r = self.http.get(self.discovery_url)
            r.raise_for_status()
            self._meta = r.json()
        return self._meta

    def authorize_url(self, state: str, nonce: str, redirect_uri: str) -> str:
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "scope": "openid",
            "state": state,
            "nonce": nonce,
        }
        return f"{self._metadata()['authorization_endpoint']}?{urlencode(params)}"

    def exchange(self, code: str, nonce: str, redirect_uri: str) -> str:
        meta = self._metadata()
        try:
            r = self.http.post(
                meta["token_endpoint"],
                data={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri},
                auth=(self.client_id, self.client_secret),
            )
        except httpx.HTTPError as e:
            raise OIDCError(f"token request failed: {e}") from e
        if r.status_code != 200 or "id_token" not in r.json():
            raise OIDCError(f"token endpoint said {r.status_code}")
        jwks = self.http.get(meta["jwks_uri"]).json()
        try:
            token = jwt.decode(r.json()["id_token"], KeySet.import_key_set(jwks))
            jwt.JWTClaimsRegistry(
                leeway=60,
                iss={"essential": True, "value": meta["issuer"]},
                aud={"essential": True, "value": self.client_id},
                nonce={"essential": True, "value": nonce},
                sub={"essential": True},
                exp={"essential": True},
            ).validate(token.claims)
        except (JoseError, ValueError) as e:
            raise OIDCError(f"bad ID token: {e}") from e
        claims = token.claims
        return str(claims["sub"])
