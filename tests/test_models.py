from kop.config import Settings
from kop.i18n import prefix
from kop.models import Release, id_segment, plugin_id
from tests.helpers import make_plugin


def test_ids():
    assert id_segment("Simple_UI.koplugin") == "simple_ui"
    assert plugin_id("AndyHazz", "bookshelf.koplugin") == "andyhazz/bookshelf"


def test_version_is_release_tag_else_date_and_commit():
    assert make_plugin().version == "v1.0"
    assert make_plugin(latest_release=None).version == "2026-12-01-abc1234"


def test_folder_keeps_author_name():
    assert make_plugin(name="simpleui.koplugin").folder == "simpleui.koplugin"
    assert make_plugin(name="readest", plugin_dirs=[]).folder == "readest.koplugin"
    assert make_plugin(name="zen-os", plugin_dirs=["zen_ui.koplugin"]).folder == "zen_ui.koplugin"


def test_upstream_url():
    assert make_plugin().upstream_url.endswith("/releases/download/v1.0/simpleui.koplugin.zip")
    assert make_plugin(latest_release=None).upstream_url == \
        "https://github.com/alice/simpleui.koplugin/archive/abc1234def.zip"
    assert make_plugin(latest_release=Release("v2", "2026-11-30T00:00:00Z", [])).upstream_url == \
        "https://github.com/alice/simpleui.koplugin/archive/refs/tags/v2.zip"


def test_paths():
    assert make_plugin().path() == "/plugin/alice/simpleui"
    assert make_plugin().path("zh-tw") == "/zh-tw/plugin/alice/simpleui"
    assert prefix("en") == "" and prefix("ja") == "/ja"


def test_settings_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("REPO_DIR", str(tmp_path))
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    s = Settings.from_env()
    assert s.db_path == tmp_path / "var" / "koplugins.sqlite" and s.site_origin == "https://koplugins.com"


def test_missing_commit_falls_back_to_default_branch():
    p = make_plugin(latest_release=None, head_oid="", default_branch="master")
    assert p.upstream_url == "https://github.com/alice/simpleui.koplugin/archive/refs/heads/master.zip"
    assert p.version == "2026-12-01-master" and p.ref == "master"
