import json
from datetime import timedelta

import httpx
import pytest

from kop.deploy import update
from tests.content_helpers import EN_DOC, page_doc, write_doc
from tests.helpers import NOW, FakeGit, make_plugin, seed_catalog


class DeployEnv:
    def __init__(self, settings):
        settings.indexnow_key = "k" * 32
        self.settings = settings
        self.posts = []
        self.http = httpx.Client(transport=httpx.MockTransport(self._handle))
        seed_catalog(settings, [make_plugin()])
        for name in ("home", "install", "about", "catalog", "privacy", "terms", "contact"):
            write_doc(settings.content_dir, "page", name, "en", page_doc(name))

    def _handle(self, request):
        self.posts.append(json.loads(request.content))
        return httpx.Response(200)

    def approve_doc(self, pid):
        write_doc(self.settings.content_dir, "plugin", pid, "en", EN_DOC | {"id": pid, "approved": True})


@pytest.fixture
def deploy_env(tmp_settings):
    return DeployEnv(tmp_settings)


def test_first_update_switches_and_writes_key_file(deploy_env):
    res = update(deploy_env.settings, NOW, deploy_env.http, FakeGit())
    assert res.switched and res.problems == []
    current = deploy_env.settings.site_dir / "current"
    assert (current / "index.html").exists() and (current / ("k" * 32 + ".txt")).read_text() == "k" * 32
    assert deploy_env.posts[0]["host"] == "koplugins.com" and "https://koplugins.com/" in deploy_env.posts[0]["urlList"]


def test_failed_check_keeps_live_site(deploy_env, monkeypatch):
    first = update(deploy_env.settings, NOW, deploy_env.http, FakeGit())
    assert first.switched
    live = (deploy_env.settings.site_dir / "current").resolve()
    monkeypatch.setattr("kop.deploy.check_site", lambda out: ["broken"])
    res = update(deploy_env.settings, NOW + timedelta(hours=1), deploy_env.http, FakeGit())
    assert not res.switched and res.problems == ["broken"]
    assert (deploy_env.settings.site_dir / "current").resolve() == live
    assert len(list(deploy_env.settings.site_dir.glob("build-*"))) == 1


def test_only_new_urls_go_to_indexnow(deploy_env):
    update(deploy_env.settings, NOW, deploy_env.http, FakeGit())
    deploy_env.approve_doc("alice/simpleui")
    res = update(deploy_env.settings, NOW + timedelta(hours=1), deploy_env.http, FakeGit())
    assert res.submitted == ["https://koplugins.com/plugin/alice/simpleui"]


def test_keeps_three_builds(deploy_env):
    for h in range(5):
        update(deploy_env.settings, NOW + timedelta(hours=h), deploy_env.http, FakeGit())
    assert len(list(deploy_env.settings.site_dir.glob("build-*"))) == 3


def test_missing_catalog_never_goes_live(deploy_env):
    assert update(deploy_env.settings, NOW, deploy_env.http, FakeGit()).switched
    (deploy_env.settings.data_dir / "catalog.json").unlink()
    res = update(deploy_env.settings, NOW + timedelta(hours=1), deploy_env.http, FakeGit())
    assert not res.switched and "catalog" in res.problems[0]


def test_site_that_lost_most_plugin_pages_never_goes_live(deploy_env):
    seed_catalog(deploy_env.settings, [make_plugin(node_id=f"N{i}", name=f"p{i}.koplugin") for i in range(20)])
    assert update(deploy_env.settings, NOW, deploy_env.http, FakeGit()).switched
    seed_catalog(deploy_env.settings, [make_plugin(node_id="N0", name="p0.koplugin")])
    res = update(deploy_env.settings, NOW + timedelta(hours=1), deploy_env.http, FakeGit())
    assert not res.switched and "plugin pages fell" in res.problems[0]
