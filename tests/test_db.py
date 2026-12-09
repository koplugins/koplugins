from datetime import date

from kop.db import Rating
from kop.packaging import Package


def test_one_review_per_account_editable(db):
    uid, created = db.upsert_user("google", "s1")
    assert created and db.upsert_user("google", "s1") == (uid, False)
    db.put_review(uid, "alice/simpleui", 4, "good", "en", "v1.0")
    db.put_review(uid, "alice/simpleui", 5, "great", "ja", "v1.1")
    [r] = db.reviews_for("alice/simpleui")
    assert (r["stars"], r["text"], r["lang"], r["version"]) == (5, "great", "ja", "v1.1")
    assert db.ratings()["alice/simpleui"] == Rating(5.0, 1, [0, 0, 0, 0, 1])


def test_display_name_shown_with_review(db):
    uid, _ = db.upsert_user("google", "s1")
    db.set_display_name(uid, "Kim")
    db.put_review(uid, "a/b", 3, "", "en", "v1")
    assert db.reviews_for("a/b")[0]["display_name"] == "Kim" and db.user(uid)["display_name"] == "Kim"
    assert db.my_review(uid, "a/b")["stars"] == 3


def test_hidden_reviews_not_counted(db):
    uid, _ = db.upsert_user("google", "s1")
    db.put_review(uid, "alice/simpleui", 4, "x", "en", "v1")
    rid = db.reviews_for("alice/simpleui")[0]["id"]
    db.set_hidden(rid, True)
    assert db.reviews_for("alice/simpleui") == [] and "alice/simpleui" not in db.ratings()


def test_owner_reply_attached(db):
    uid, _ = db.upsert_user("google", "s1")
    db.put_review(uid, "a/b", 4, "x", "en", "v1")
    rid = db.reviews_for("a/b")[0]["id"]
    db.reply(rid, "Thanks!")
    assert db.reviews_for("a/b")[0]["reply"]["text"] == "Thanks!"
    assert [r["id"] for r in db.reviews_since(0)] == [rid]


def test_delete_user_removes_reviews_and_sessions(db):
    uid, _ = db.upsert_user("google", "s1")
    tok = db.new_session(uid)
    assert db.session_user(tok)["id"] == uid
    db.put_review(uid, "a/b", 3, "", "en", "v1")
    db.delete_user(uid)
    assert db.session_user(tok) is None and db.reviews_for("a/b") == []


def test_download_counted_once_per_ip_per_day(db):
    assert db.count_download("a/b", "2026-12-09", "h1") is True
    assert db.count_download("a/b", "2026-12-09", "h1") is False
    assert db.count_download("a/b", "2026-12-10", "h1") is True
    assert db.download_totals() == {"a/b": 2}


def test_weekly_downloads_oldest_first(db):
    db.count_download("a/b", "2026-12-09", "h1")
    db.count_download("a/b", "2026-12-01", "h1")
    weeks = db.weekly_downloads(date(2026, 12, 9), weeks=3)["a/b"]
    assert weeks == [0, 1, 1]


def test_builds(db):
    pkg = Package("a.koplugin-v1.zip", "a.koplugin", b"zip", "f" * 64, 3)
    db.add_build("o/a", "v1", pkg, "2026-12-09T00:00:00+00:00")
    db.add_build("o/a", "v2", Package("a.koplugin-v2.zip", "a.koplugin", b"zip", "e" * 64, 3), "2026-12-10T00:00:00+00:00")
    assert [b["version"] for b in db.builds_for("o/a")] == ["v2", "v1"]
    assert db.get_build("o/a", "v1")["sha256"] == "f" * 64 and list(db.all_builds()) == ["o/a"]
    db.remove_build("o/a", "v1")
    assert db.get_build("o/a", "v1") is None
