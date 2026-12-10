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


def test_rename_moves_everything_keyed_by_the_old_id(tmp_settings):
    import json

    from kop.db import DB
    from kop.hosting import HostingRules
    from kop.packaging import Package
    from kop.store import FileStore
    from tests.content_helpers import EN_DOC, write_doc
    from tests.helpers import make_plugin

    seed_catalog(tmp_settings, [make_plugin()])
    (tmp_settings.data_dir / "ids.json").write_text(json.dumps({"R_1": {"id": "alice/simpleui", "base": "alice/simpleui", "old": []}}))
    db = DB(tmp_settings.db_path)
    uid, _ = db.upsert_user("google", "s1")
    db.put_review(uid, "alice/simpleui", 5, "great", "en", "v1.0")
    db.count_download("alice/simpleui", "2026-12-09", "h")
    pkg = Package("simpleui.koplugin-v1.0.zip", "simpleui.koplugin", b"z", "a" * 64, 1)
    FileStore(tmp_settings.files_dir).save("alice/simpleui", pkg)
    db.add_build("alice/simpleui", "v1.0", pkg, "2026-12-09T00:00:00+00:00")
    rules = HostingRules.load(tmp_settings.data_dir / "hosting.json")
    rules.opt_out("alice/simpleui")
    rules.save()
    (tmp_settings.data_dir / "meta.json").write_text(json.dumps({"alice/simpleui": {"category": "sync"}}))
    write_doc(tmp_settings.content_dir, "plugin", "alice/simpleui", "en", EN_DOC | {"approved": True})

    git = FakeGit()
    run_crawl(tmp_settings, FakeGH([make_repo(name="simple-ui.koplugin")]), NOW, git)

    new = "alice/simple-ui"
    assert [r["text"] for r in db.reviews_for(new)] == ["great"] and db.download_totals() == {new: 1}
    assert db.get_build(new, "v1.0") and FileStore(tmp_settings.files_dir).path_for(new, pkg.filename).exists()
    assert HostingRules.load(tmp_settings.data_dir / "hosting.json").data["opted_out"] == [new]
    assert json.loads((tmp_settings.data_dir / "meta.json").read_text()) == {new: {"category": "sync"}}
    moved = tmp_settings.content_dir / "plugins" / "alice" / "simple-ui" / "en.json"
    assert json.loads(moved.read_text())["id"] == new
    assert not (tmp_settings.content_dir / "plugins" / "alice" / "simpleui").exists()
    assert read_catalog(tmp_settings.data_dir / "catalog.json")[0].category == "sync"
    assert set(git.committed[0]) >= {"data/catalog.json", "data/ids.json", "data/hosting.json", "data/meta.json", "content"}


def test_rename_moves_id_keyed_content_files(tmp_settings):
    """Feedback, taglines, display names and the off-home list are keyed by plugin id inside JSON files."""
    import json

    from tests.helpers import make_plugin

    def put(rel, data):
        p = tmp_settings.content_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")

    def get(rel):
        return json.loads((tmp_settings.content_dir / rel).read_text())

    seed_catalog(tmp_settings, [make_plugin()])
    (tmp_settings.data_dir / "ids.json").write_text(json.dumps({"R_1": {"id": "alice/simpleui", "base": "alice/simpleui", "old": []}}))
    point = {"text": "Readers like it.", "url": "https://github.com/alice/simpleui/issues/1", "where": "GitHub", "date": "2026-03"}
    put("feedback/en.json", {"z/first": [point], "alice/simpleui": [point]})
    put("feedback/ja.json", {"alice/simpleui": ["読者に好評。"]})
    put("taglines/en.json", {"alice/simpleui": "A simpler home screen."})
    put("names.json", {"alice/simpleui": "SimpleUI"})
    put("home.json", {"not_on_home": ["alice/simpleui"]})

    git = FakeGit()
    run_crawl(tmp_settings, FakeGH([make_repo(name="simple-ui.koplugin")]), NOW, git)

    new = "alice/simple-ui"
    assert list(get("feedback/en.json")) == ["z/first", new]  # ranked order kept
    assert get("feedback/ja.json") == {new: ["読者に好評。"]}
    assert get("taglines/en.json") == {new: "A simpler home screen."}
    assert get("names.json") == {new: "SimpleUI"}
    assert get("home.json") == {"not_on_home": [new]}
    assert "content" in git.committed[0]
