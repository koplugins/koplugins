from kop.catalog import build_catalog, read_catalog, write_catalog
from kop.categories import CATEGORIES, guess_category
from kop.ids import IdRegistry
from tests.helpers import DENY, NOW, TODAY, make_plugin, make_repo


def test_build_catalog_keeps_vanished_listed_plugin(tmp_path):
    prev = [make_plugin(node_id="GONE", name="gone.koplugin")]
    out = build_catalog([make_repo()], TODAY, DENY, IdRegistry(tmp_path / "i.json"), {}, prev)
    gone = next(p for p in out if p.details.node_id == "GONE")
    assert gone.level == "listed" and gone.maintained is False and gone.featured is False


def test_meta_category_overrides_guess(tmp_path):
    out = build_catalog([make_repo()], TODAY, DENY, IdRegistry(tmp_path / "i.json"), {"alice/simpleui": {"category": "sync"}}, [])
    assert out[0].category == "sync"


def test_ignored_repos_left_out(tmp_path):
    out = build_catalog([make_repo(is_fork=True)], TODAY, DENY, IdRegistry(tmp_path / "i.json"), {}, [])
    assert out == []


def test_previously_listed_below_bar_stays_listed(tmp_path):
    prev = [make_plugin(stars=12)]
    out = build_catalog([make_repo(stars=1)], TODAY, DENY, IdRegistry(tmp_path / "i.json"), {}, prev)
    assert out[0].level == "listed" and out[0].featured is False


def test_catalog_round_trip(tmp_path):
    p = [make_plugin()]
    write_catalog(tmp_path / "c.json", p, NOW)
    assert read_catalog(tmp_path / "c.json") == p


def test_categories():
    assert CATEGORIES == ["interface", "library", "reading", "sync", "dictionary", "sleep-screen",
                          "book-sources", "ai", "tools", "other"]
    assert guess_category(make_repo(name="hardcover.koplugin", description="Sync progress", topics=[])) == "sync"


def test_newly_denied_plugin_is_dropped_not_carried_over(tmp_path):
    prev = [make_plugin(node_id="P", owner="pirate", name="shadowlib.koplugin")]
    deny = {"repos": ["pirate/shadowlib.koplugin"], "domains": []}
    out = build_catalog([make_repo(node_id="P", owner="pirate", name="shadowlib.koplugin")], TODAY, deny,
                        IdRegistry(tmp_path / "i.json"), {}, prev)
    assert out == []
    assert build_catalog([], TODAY, deny, IdRegistry(tmp_path / "j.json"), {}, prev) == []


def test_listed_plugin_that_becomes_a_fork_keeps_its_page(tmp_path):
    prev = [make_plugin(node_id="F")]
    out = build_catalog([make_repo(node_id="F", is_fork=True)], TODAY, DENY, IdRegistry(tmp_path / "i.json"), {}, prev)
    assert [(p.level, p.maintained) for p in out] == [("listed", False)]
