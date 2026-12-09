import pytest
from fastapi.testclient import TestClient

from kop.api.app import create_app
from kop.db import DB
from kop.github import GitHubError, ReleaseNote
from kop.packaging import Package
from kop.store import FileStore
from tests.helpers import make_plugin, seed_catalog


class FakeGH:
    def __init__(self):
        self.readme_calls = 0
        self.fail = False

    def readme(self, owner, name):
        self.readme_calls += 1
        if self.fail:
            raise GitHubError("down")
        return "# SimpleUI\n\n![shot](docs/shot.png)"

    def releases(self, owner, name, n=10):
        if self.fail:
            raise GitHubError("down")
        return [ReleaseNote("v1.0", "2026-11-30T00:00:00Z", "Fixed **X**")]


class ApiEnv:
    def __init__(self, settings):
        seed_catalog(settings, [make_plugin()])
        self.gh = FakeGH()
        self.db = DB(settings.db_path)
        self.store = FileStore(settings.files_dir)
        self.c = TestClient(create_app(settings, gh=self.gh, builder=lambda p: None), follow_redirects=False)

    def get(self, url):
        return self.c.get(url)

    def seed_build(self, pid, version):
        pkg = Package(f"simpleui.koplugin-{version}.zip", "simpleui.koplugin", b"zip", "b" * 64, 3)
        self.store.save(pid, pkg)
        self.db.add_build(pid, version, pkg, "2026-12-09T00:00:00+00:00")


@pytest.fixture
def api_env(tmp_settings):
    return ApiEnv(tmp_settings)


def test_readme_rendered_and_cached(api_env):
    r = api_env.get("/api/v1/plugin/alice/simpleui/readme")
    assert r.status_code == 200 and "raw.githubusercontent.com/alice/simpleui.koplugin/main/docs/shot.png" in r.json()["html"]
    api_env.get("/api/v1/plugin/alice/simpleui/readme")
    assert api_env.gh.readme_calls == 1


def test_github_down_is_502(api_env):
    api_env.gh.fail = True
    r = api_env.get("/api/v1/plugin/alice/simpleui/readme")
    assert r.status_code == 502 and r.json() == {"error": "github"}
    assert api_env.get("/api/v1/plugin/alice/simpleui/changes").status_code == 502


def test_changes(api_env):
    [rel] = api_env.get("/api/v1/plugin/alice/simpleui/changes").json()["releases"]
    assert rel["tag"] == "v1.0" and rel["date"] == "2026-11-30" and "<strong>X</strong>" in rel["html"]


def test_details_lists_versions_with_checksums(api_env):
    api_env.seed_build("alice/simpleui", "v1.0")
    body = api_env.get("/api/v1/plugin/alice/simpleui").json()
    v = body["versions"][0]
    assert v["download_url"] == "/download/alice/simpleui/v1.0" and len(v["sha256"]) == 64 and v["size"] == 3
    assert body["id"] == "alice/simpleui" and body["author"] == "alice" and body["folder"] == "simpleui.koplugin"
    assert body["mode"] == "prepared" and body["page_url"] == "https://koplugins.com/plugin/alice/simpleui"
    assert body["rating"] is None and body["downloads"] == 0


def test_unknown_plugin_404(api_env):
    assert api_env.get("/api/v1/plugin/nobody/nothing").status_code == 404


def test_stale_readme_served_when_github_is_down(api_env, monkeypatch):
    api_env.get("/api/v1/plugin/alice/simpleui/readme")
    monkeypatch.setattr("kop.api.plugins.README_TTL", 0)
    api_env.gh.fail = True
    r = api_env.get("/api/v1/plugin/alice/simpleui/readme")
    assert r.status_code == 200 and "docs/shot.png" in r.json()["html"]


def test_api_github_client_fails_fast(tmp_settings):
    from kop.api.app import create_app
    app = create_app(tmp_settings, builder=lambda p: None)
    assert app.state.gh.retries == 1 and app.state.gh.http.timeout.read <= 5
