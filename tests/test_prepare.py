from dataclasses import dataclass
from datetime import timedelta

import pytest

from kop.db import DB
from kop.github import GitHubError
from kop.hosting import HostingRules
from kop.models import Release
from kop.prepare import build_one, prepare, refresh_featured
from kop.store import FileStore
from tests.helpers import NOW, make_plugin, make_repo, seed_catalog, zip_bytes

ASSET = "https://github.com/alice/simpleui.koplugin/releases/download/v1.0/simpleui.koplugin.zip"
ASSET1 = "https://example.test/docs.zip"
ASSET2 = "https://example.test/plugin.zip"
BROKEN = "https://example.test/broken.zip"


class FakeGH:
    def __init__(self):
        self.files = {ASSET: zip_bytes({"simpleui.koplugin/_meta.lua": "", "simpleui.koplugin/main.lua": ""}),
                      BROKEN: b"<html>oops</html>"}
        self.downloaded: list[str] = []
        self.details_result = []

    def download(self, url, **kw):
        self.downloaded.append(url)
        if url not in self.files:
            raise GitHubError(f"404 {url}")
        return self.files[url]

    def license_file(self, owner, name):
        return None

    def details(self, node_ids):
        return [d for d in self.details_result if d.node_id in node_ids]


@dataclass
class Env:
    settings: object
    gh: FakeGH
    store: FileStore
    db: DB
    rules: HostingRules


@pytest.fixture
def env(tmp_settings):
    return Env(tmp_settings, FakeGH(), FileStore(tmp_settings.files_dir), DB(tmp_settings.db_path),
               HostingRules.load(tmp_settings.data_dir / "hosting.json"))


def test_prepares_new_release_once(env):
    rep = prepare([make_plugin(stars=12)], env.rules, env.gh, env.store, env.db, NOW)
    assert rep.built == ["alice/simpleui"] and env.db.get_build("alice/simpleui", "v1.0")
    assert env.store.path_for("alice/simpleui", "simpleui.koplugin-v1.0.zip").exists()
    assert prepare([make_plugin(stars=12)], env.rules, env.gh, env.store, env.db, NOW).built == []


def test_falls_back_to_next_asset_then_source(env):
    env.gh.files.update({ASSET1: zip_bytes({"docs/x.md": ""}), ASSET2: zip_bytes({"a.koplugin/_meta.lua": ""})})
    build_one(make_plugin(stars=12, latest_release=Release("v1", "", [ASSET1, ASSET2])), env.gh, env.store, env.db, env.rules, NOW)
    assert env.gh.downloaded == [ASSET1, ASSET2]


def test_keeps_two_versions_for_prepared(env):
    for i, tag in enumerate(("v1", "v2", "v3")):
        build_one(make_plugin(stars=12, latest_release=Release(tag, "", [ASSET])), env.gh, env.store, env.db, env.rules,
                  NOW + timedelta(minutes=i))
    assert [b["version"] for b in env.db.builds_for("alice/simpleui")] == ["v3", "v2"]
    assert not env.store.path_for("alice/simpleui", "simpleui.koplugin-v1.zip").exists()


def test_keeps_one_version_on_demand_plus_pin(env):
    for i, tag in enumerate(("v1", "v2")):
        build_one(make_plugin(stars=3, latest_release=Release(tag, "", [ASSET])), env.gh, env.store, env.db, env.rules,
                  NOW + timedelta(minutes=i))
    assert [b["version"] for b in env.db.builds_for("alice/simpleui")] == ["v2"]
    env.rules.pin("alice/simpleui", "v2")
    build_one(make_plugin(stars=3, latest_release=Release("v3", "", [ASSET])), env.gh, env.store, env.db, env.rules,
              NOW + timedelta(minutes=5))
    assert [b["version"] for b in env.db.builds_for("alice/simpleui")] == ["v3", "v2"]


def test_one_failure_does_not_stop_others(env):
    rep = prepare([make_plugin(stars=12, node_id="B", name="bad", latest_release=Release("v1", "", [BROKEN])),
                   make_plugin(stars=12)], env.rules, env.gh, env.store, env.db, NOW)
    assert rep.built == ["alice/simpleui"] and "alice/bad" in rep.failed


def test_refresh_does_not_reversion_no_release_plugins(env):
    seed_catalog(env.settings, [make_plugin(stars=12, latest_release=None)])
    env.gh.details_result = [make_repo(stars=12, latest_release=None, head_oid="fffffff000", head_date="2026-12-09T00:00:00Z")]
    assert refresh_featured(env.settings, env.gh)[0].version == "2026-12-01-abc1234"


def test_refresh_picks_up_new_release(env):
    seed_catalog(env.settings, [make_plugin(stars=12)])
    env.gh.details_result = [make_repo(stars=12, latest_release=Release("v2.0", "2026-12-09T00:00:00Z", [ASSET]))]
    assert refresh_featured(env.settings, env.gh)[0].version == "v2.0"


def test_skips_github_mode_and_on_demand(env):
    env.rules.opt_out("alice/simpleui")
    assert prepare([make_plugin(stars=12), make_plugin(node_id="L", name="low", stars=3)], env.rules, env.gh,
                   env.store, env.db, NOW).built == []


def test_run_releases_pulls_and_commits_the_refreshed_catalog(env):
    from kop.prepare import run_releases
    from tests.helpers import FakeGit
    seed_catalog(env.settings, [make_plugin(stars=12)])
    env.gh.details_result = [make_repo(stars=12, latest_release=Release("v2.0", "2026-12-09T00:00:00Z", [ASSET]))]
    git = FakeGit()
    rep = run_releases(env.settings, env.gh, git, env.store, env.db, NOW)
    assert git.pulled and git.committed == [["data/catalog.json"]] and rep.built == ["alice/simpleui"]
