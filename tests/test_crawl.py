import pytest

from kop.catalog import read_catalog
from kop.crawl import run_crawl
from kop.github import GitHubError
from kop.health import ping
from tests.helpers import NOW, FakeGit, make_repo, seed_catalog


class FakeGH:
    def __init__(self, repos=(), error=None):
        self.repos, self.error = list(repos), error

    def discover(self):
        if self.error:
            raise self.error
        return self.repos


def test_crawl_writes_catalog_and_ids_and_commits(tmp_settings):
    git = FakeGit()
    res = run_crawl(tmp_settings, FakeGH([make_repo()]), NOW, git)
    assert res.listed == 1 and res.featured == 1 and res.new_ids == ["alice/simpleui"] and res.aborted is None
    assert read_catalog(tmp_settings.data_dir / "catalog.json")[0].id == "alice/simpleui"
    assert git.committed == [["data/catalog.json", "data/ids.json"]] and git.pulled


def test_crawl_aborts_on_big_drop_and_keeps_old_catalog(tmp_settings):
    seed_catalog(tmp_settings, n_listed=10)
    git = FakeGit()
    res = run_crawl(tmp_settings, FakeGH([make_repo(node_id=f"N{i}", name=f"p{i}.koplugin") for i in range(7)]), NOW, git)
    assert res.aborted and "listed" in res.aborted
    assert len(read_catalog(tmp_settings.data_dir / "catalog.json")) == 10 and git.committed == []


def test_crawl_github_error_keeps_old_catalog(tmp_settings):
    seed_catalog(tmp_settings, n_listed=3)
    with pytest.raises(GitHubError):
        run_crawl(tmp_settings, FakeGH(error=GitHubError("502")), NOW, FakeGit())
    assert len(read_catalog(tmp_settings.data_dir / "catalog.json")) == 3


def test_ping_urls():
    calls = []

    class H:
        def get(self, url, timeout):
            calls.append(("GET", url))

        def post(self, url, content, timeout):
            calls.append(("POST", url, content))

    ping(H(), "https://hc.example/abc", "start")
    ping(H(), "https://hc.example/abc", "success")
    ping(H(), "https://hc.example/abc", "fail", "boom")
    ping(H(), "", "fail", "ignored")
    assert calls == [("GET", "https://hc.example/abc/start"), ("GET", "https://hc.example/abc"),
                     ("POST", "https://hc.example/abc/fail", "boom")]
