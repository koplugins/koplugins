from kop.levels import classify
from tests.helpers import DENY, TODAY, make_repo


def test_levels():
    assert classify(make_repo(stars=12), TODAY, DENY, False) == ("listed", True, True)
    assert classify(make_repo(stars=3), TODAY, DENY, False) == ("listed", False, True)
    assert classify(make_repo(stars=1), TODAY, DENY, False) == ("known", False, True)
    assert classify(make_repo(is_fork=True), TODAY, DENY, False)[0] == "ignored"
    assert classify(make_repo(owner="ZlibraryKO", name="zlibrary.koplugin"), TODAY, DENY, False)[0] == "ignored"


def test_once_listed_stays_listed_unmaintained_not_featured():
    assert classify(make_repo(stars=50, is_archived=True), TODAY, DENY, True) == ("listed", False, False)


def test_stale_or_readmeless_is_known():
    assert classify(make_repo(pushed_at="2025-01-01T00:00:00Z"), TODAY, DENY, False) == ("known", False, False)
    assert classify(make_repo(has_readme=False), TODAY, DENY, False) == ("known", False, False)


def test_not_a_plugin_is_ignored():
    r = make_repo(has_meta_lua=False, plugin_dirs=[], latest_release=None)
    assert classify(r, TODAY, DENY, False)[0] == "ignored"
