from kop.moderation import format_review, list_new
from tests.helpers import NOW


def test_moderation_hide_and_reply(db):
    uid, _ = db.upsert_user("google", "s1")
    db.set_display_name(uid, "Kim")
    db.put_review(uid, "alice/simpleui", 2, "crashes on Kobo", "en", "v1.0")
    [r] = list_new(db, 7, None)
    line = format_review(r)
    assert f"#{r['id']}" in line and "alice/simpleui" in line and "★2" in line and "crashes on Kobo" in line and "Kim" in line
    db.reply(r["id"], "Fixed in v1.1")
    db.set_hidden(r["id"], True)
    assert db.reviews_for("alice/simpleui") == []
    assert "[hidden]" in format_review(db.review(r["id"])) and "Fixed in v1.1" in format_review(db.review(r["id"]))


def test_list_new_respects_days(db):
    uid, _ = db.upsert_user("google", "s1")
    db.put_review(uid, "a/b", 5, "", "en", "v1")
    assert list_new(db, 7, None) and list_new(db, 7, NOW.replace(year=2030)) == []
