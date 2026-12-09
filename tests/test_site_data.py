from kop.db import Rating
from kop.site.data import home_rows
from tests.helpers import make_plugin

pa = make_plugin(owner="a", name="a", node_id="A")
pb = make_plugin(owner="b", name="b", node_id="B")
low_stars = make_plugin(owner="low", name="x", node_id="L", stars=3)
high_stars = make_plugin(owner="high", name="y", node_id="H", stars=99)


def test_top_rated_needs_three_reviews():
    rows = home_rows([pa, pb], {"a/a": Rating(5.0, 2, [0, 0, 0, 0, 2]), "b/b": Rating(4.0, 3, [0, 0, 0, 3, 0])}, {})
    assert [p.id for p in rows["top_rated"]] == ["b/b"]


def test_most_downloaded_uses_stars_until_500_downloads():
    assert home_rows([low_stars, high_stars], {}, {"low/x": 400})["popular"][0] is high_stars
    assert home_rows([low_stars, high_stars], {}, {"low/x": 500})["most_downloaded"][0] is low_stars


def test_recent_and_new_rows():
    old = make_plugin(owner="o", name="old", node_id="O", pushed_at="2026-01-01T00:00:00Z", created_at="2024-01-01T00:00:00Z")
    fresh = make_plugin(owner="f", name="fresh", node_id="F", pushed_at="2026-12-08T00:00:00Z", created_at="2026-12-01T00:00:00Z")
    rows = home_rows([old, fresh], {}, {})
    assert rows["recently_updated"][0] is fresh and rows["new"][0] is fresh


def test_popular_label_until_500_downloads():
    assert "popular" in home_rows([pa], {}, {}) and "most_downloaded" not in home_rows([pa], {}, {})
    assert "most_downloaded" in home_rows([pa], {}, {"a/a": 500})


def test_plugins_kept_off_home_are_in_no_home_row():
    rows = home_rows([low_stars, high_stars], {}, {}, not_on_home={"high/y"})
    assert all(high_stars not in row for row in rows.values()) and rows["popular"] == [low_stars]
