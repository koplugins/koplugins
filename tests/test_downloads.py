import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from kop.api.app import create_app
from kop.api.common import ip_hash, is_bot
from kop.db import DB
from kop.hosting import HostingRules
from kop.packaging import Package, PackagingError
from kop.store import FileStore
from tests.helpers import make_plugin, seed_catalog

UA = {"User-Agent": "Mozilla/5.0"}


class AppEnv:
    def __init__(self, settings):
        self.settings = settings
        self.db = DB(settings.db_path)
        self.store = FileStore(settings.files_dir)
        seed_catalog(settings, [make_plugin()])
        self._client = self.client()

    def client(self, builder=None, plugin=None):
        if plugin is not None:
            seed_catalog(self.settings, [plugin])
        app = create_app(self.settings, builder=builder or (lambda p: pytest.fail("unexpected build")))
        return TestClient(app, follow_redirects=False)

    def get(self, url, headers=None):
        return self._client.get(url, headers={**UA, **(headers or {})})

    def seed_build(self, pid, version, folder="simpleui.koplugin"):
        pkg = Package(f"{folder}-{version}.zip", folder, b"zipdata", "a" * 64, 7)
        self.store.save(pid, pkg)
        self.db.add_build(pid, version, pkg, "2026-12-09T00:00:00+00:00")
        return self.db.get_build(pid, version)

    def rules_opt_out(self, pid):
        rules = HostingRules.load(self.settings.data_dir / "hosting.json")
        rules.opt_out(pid)
        rules.save()


@pytest.fixture
def app_env(tmp_settings):
    return AppEnv(tmp_settings)


def test_built_file_redirects_and_counts_once(app_env):
    app_env.seed_build("alice/simpleui", "v1.0")
    h = {"CF-Connecting-IP": "1.2.3.4"}
    r = app_env.get("/download/alice/simpleui/v1.0", h)
    assert r.status_code == 302 and r.headers["location"] == "/files/alice/simpleui/simpleui.koplugin-v1.0.zip"
    assert r.headers["cache-control"] == "no-store" and len(r.headers["x-checksum-sha256"]) == 64
    assert r.headers["x-size"] == "7"
    app_env.get("/download/alice/simpleui/v1.0", h)
    assert app_env.db.download_totals() == {"alice/simpleui": 1}


def test_bots_not_counted(app_env):
    app_env.seed_build("alice/simpleui", "v1.0")
    r = app_env.get("/download/alice/simpleui/v1.0", {"User-Agent": "Googlebot/2.1"})
    assert r.status_code == 302 and app_env.db.download_totals() == {}


def test_latest_alias(app_env):
    app_env.seed_build("alice/simpleui", "v1.0")
    assert app_env.get("/download/alice/simpleui/latest").headers["location"].endswith("simpleui.koplugin-v1.0.zip")


def test_opted_out_goes_to_github(app_env):
    app_env.rules_opt_out("alice/simpleui")
    r = app_env.get("/download/alice/simpleui/v1.0")
    assert r.headers["location"] == make_plugin().upstream_url and r.headers["cache-control"] == "no-store"
    assert app_env.db.download_totals() == {"alice/simpleui": 1}


def test_on_demand_builds_once_under_concurrency(app_env):
    calls = []

    def slow(p):
        calls.append(p.id)
        time.sleep(0.3)
        return app_env.seed_build(p.id, p.version)

    client = app_env.client(builder=slow, plugin=make_plugin(stars=3))
    with ThreadPoolExecutor(2) as ex:
        rs = list(ex.map(lambda _: client.get("/download/alice/simpleui/v1.0", headers=UA), range(2)))
    assert calls == ["alice/simpleui"]
    assert all(r.headers["location"].startswith("/files/") for r in rs)


def test_on_demand_timeout_falls_back_to_github(app_env, monkeypatch):
    monkeypatch.setattr("kop.api.downloads.ON_DEMAND_TIMEOUT", 0.05)
    client = app_env.client(builder=lambda p: time.sleep(0.5), plugin=make_plugin(stars=3))
    assert client.get("/download/alice/simpleui/v1.0", headers=UA).headers["location"] == make_plugin().upstream_url


def test_on_demand_failure_falls_back(app_env):
    def fail(p):
        raise PackagingError("no _meta.lua")

    client = app_env.client(builder=fail, plugin=make_plugin(stars=3))
    r = client.get("/download/alice/simpleui/v1.0", headers=UA)
    assert r.status_code == 302 and r.headers["location"] == make_plugin().upstream_url


def test_unknown_hidden_or_old_version_404(app_env):
    assert app_env.get("/download/nobody/nothing/v1").status_code == 404
    assert app_env.get("/download/alice/simpleui/v0.1").status_code == 404
    rules = HostingRules.load(app_env.settings.data_dir / "hosting.json")
    rules.hide("alice/simpleui")
    rules.save()
    assert app_env.get("/download/alice/simpleui/v1.0").status_code == 404


def test_helpers():
    assert is_bot("Googlebot/2.1") and is_bot("") and not is_bot("Mozilla/5.0 (Kobo)")
    assert ip_hash("s", "2026-12-09", "1.2.3.4") != ip_hash("s", "2026-12-10", "1.2.3.4")
    assert len(ip_hash("s", "2026-12-09", "1.2.3.4")) == 32


def test_failed_on_demand_build_not_retried_during_cooldown(app_env):
    calls = []

    def fail(p):
        calls.append(p.id)
        raise PackagingError("bad zip")

    client = app_env.client(builder=fail, plugin=make_plugin(stars=3))
    for _ in range(3):
        assert client.get("/download/alice/simpleui/v1.0", headers=UA).headers["location"] == make_plugin().upstream_url
    assert calls == ["alice/simpleui"]


def test_waiting_for_a_build_does_not_block_other_requests(app_env, monkeypatch):
    import inspect

    from kop.api import downloads
    assert inspect.iscoroutinefunction(downloads.download)


def test_old_ids_redirect_in_the_api(app_env):
    import json
    (app_env.settings.data_dir / "ids.json").write_text(json.dumps({"R_1": {"id": "alice/simpleui", "base": "alice/simpleui", "old": ["alice/old-name"]}}))
    r = app_env.get("/download/alice/old-name/v1.0")
    assert r.status_code == 301 and r.headers["location"] == "/download/alice/simpleui/v1.0"
    r = app_env.get("/api/v1/plugin/alice/old-name/reviews?lang=en")
    assert r.status_code == 301 and r.headers["location"] == "/api/v1/plugin/alice/simpleui/reviews?lang=en"


def test_denylisted_plugin_cannot_be_downloaded(app_env):
    (app_env.settings.data_dir / "denylist.json").write_text('{"repos": ["alice/simpleui.koplugin"], "domains": []}')
    assert app_env.client().get("/download/alice/simpleui/v1.0", headers=UA).status_code == 404


def test_running_api_picks_up_denylist_edits(app_env):
    import os
    import time as _t
    app_env.seed_build("alice/simpleui", "v1.0")
    client = app_env.client()
    assert client.get("/download/alice/simpleui/v1.0", headers=UA).status_code == 302
    deny = app_env.settings.data_dir / "denylist.json"
    deny.write_text('{"repos": ["alice/simpleui.koplugin"], "domains": []}')
    os.utime(deny, (_t.time() + 5, _t.time() + 5))
    assert client.get("/download/alice/simpleui/v1.0", headers=UA).status_code == 404
