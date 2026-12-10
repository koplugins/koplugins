import pytest
from fastapi.testclient import TestClient

from kop.dev import dev_app
from tests.content_helpers import page_doc, write_doc
from tests.helpers import make_plugin, seed_catalog


@pytest.fixture
def tmp_settings_with_seed(tmp_settings):
    seed_catalog(tmp_settings, [make_plugin()])
    for name in ("home", "install", "about"):
        write_doc(tmp_settings.content_dir, "page", name, "en", page_doc(name))
    return tmp_settings


def test_dev_serves_site_and_api(tmp_settings_with_seed):
    c = TestClient(dev_app(tmp_settings_with_seed))
    assert c.get("/").status_code == 200 and "koplugins" in c.get("/").text
    assert c.get("/plugin/alice/simpleui").status_code == 200
    assert c.get("/static/script.js").status_code == 200
    assert c.get("/api/v1/catalog.json").json()["plugins"][0]["id"] == "alice/simpleui"
    assert c.get("/api/v1/me").json()["signed_in"] is False
    assert c.get("/nope").status_code == 404


def test_dev_pages_are_always_rechecked(tmp_settings_with_seed):
    """After a rebuild the browser must show the new page, not a copy it kept from the last preview."""
    c = TestClient(dev_app(tmp_settings_with_seed))
    for path in ("/plugin/alice/simpleui", "/static/script.js", "/nope"):
        assert c.get(path).headers.get("cache-control") == "no-cache", path


def test_dev_fake_login_only_when_enabled(tmp_settings_with_seed, monkeypatch):
    c = TestClient(dev_app(tmp_settings_with_seed), follow_redirects=False)
    assert c.get("/api/v1/auth/login/dev").status_code == 404
    monkeypatch.setenv("KOP_DEV_FAKE_LOGIN", "1")
    c = TestClient(dev_app(tmp_settings_with_seed), base_url="http://127.0.0.1:8000")
    c.get("/api/v1/auth/login/dev", params={"return_to": "http://127.0.0.1:8000/"})
    assert c.get("/api/v1/me").json()["signed_in"] is True
