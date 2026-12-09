import json

import pytest

from kop.config import Settings


@pytest.fixture
def tmp_settings(tmp_path):
    repo, var = tmp_path / "repo", tmp_path / "var"
    (repo / "data").mkdir(parents=True)
    (repo / "content").mkdir()
    var.mkdir()
    (repo / "data" / "denylist.json").write_text(json.dumps({"repos": ["ZlibraryKO/zlibrary.koplugin"], "domains": []}))
    (repo / "data" / "meta.json").write_text("{}")
    (repo / "data" / "ids.json").write_text("{}")
    return Settings(repo_dir=repo, var_dir=var)


@pytest.fixture
def db(tmp_path):
    from kop.db import DB

    return DB(str(tmp_path / "t.sqlite"))


class FakeProvider:
    def __init__(self, sub="sub-1"):
        self.sub = sub

    def authorize_url(self, state, nonce, redirect_uri):
        return f"https://idp.test/auth?state={state}&redirect_uri={redirect_uri}"

    def exchange(self, code, nonce, redirect_uri):
        return self.sub


class AuthClient:
    ORIGIN = {"Origin": "https://koplugins.com"}

    def __init__(self, settings, sub="sub-1"):
        from fastapi.testclient import TestClient

        from kop.api.app import create_app

        self.app = create_app(settings, providers={"google": FakeProvider(sub)}, builder=lambda p: None)
        self.c = TestClient(self.app, base_url="https://testserver", follow_redirects=False)

    def sign_in(self, return_to="https://koplugins.com/"):
        from urllib.parse import parse_qs, urlparse

        r = self.c.get("/api/v1/auth/login/google", params={"return_to": return_to})
        state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
        return self.c.get("/api/v1/auth/callback/google", params={"code": "c", "state": state})

    def __getattr__(self, name):
        return getattr(self.c, name)


@pytest.fixture
def auth_client(tmp_settings):
    from tests.helpers import make_plugin, seed_catalog

    seed_catalog(tmp_settings, [make_plugin()])
    return AuthClient(tmp_settings)


@pytest.fixture
def site(tmp_settings, tmp_path):
    from tests.site_helpers import Site

    return Site(tmp_settings, tmp_path)
