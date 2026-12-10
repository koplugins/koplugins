import json

from kop.content import check_content, validate_feedback
from tests.helpers import DENY

GOOD = {"text": "Readers like it.", "url": "https://www.mobileread.com/forums/showthread.php?t=1",
        "where": "MobileRead", "date": "2026-03"}


def write_feedback(content_dir, lang, mapping):
    p = content_dir / "feedback" / f"{lang}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(mapping, ensure_ascii=False))


def test_valid_feedback_passes():
    assert validate_feedback({"en": {"a/b": [GOOD]}, "ja": {"a/b": ["読者に好評。"]}}, DENY) == []


def test_feedback_rules():
    bad = {"en": {"a/b": [GOOD] * 4,
                  "c/d": [{**GOOD, "url": "http://reddit.com/x"}, {**GOOD, "url": "https://reddit.com.evil.io/x"},
                          {**GOOD, "text": "see <script>"}],
                  "e/f": [{**GOOD, "date": "March 2026"}, {**GOOD, "where": ""}],
                  "g/h": [{**GOOD, "text": "x" * 161}, {**GOOD, "text": "see example.com"},
                          {**GOOD, "url": "https://github.com/z-lib.org/x"}]},
           "ja": {"e/f": ["一つだけ"], "g/h": ["あ" * 81, "い", "う"]}}
    msgs = validate_feedback(bad, DENY)
    for part in ["feedback/en.json: a/b: 4 points; at most 3", "c/d: source must be https",
                 "c/d: source not on an allowed site", "c/d: contains < or >", "e/f: date must be YYYY-MM",
                 "e/f: where is empty", "feedback/ja.json: e/f: 1 points; English has 2",
                 "g/h: 161 characters; at most 160", "g/h: contains a link", "g/h: source names a denied site",
                 "feedback/ja.json: g/h: 81 characters; at most 80"]:
        assert any(part in m for m in msgs), part


def test_check_content_reports_feedback(tmp_settings):
    write_feedback(tmp_settings.content_dir, "en", {"a/b": [{**GOOD, "text": ""}]})
    assert any(p.startswith("feedback/en.json: a/b: empty") for p in check_content(tmp_settings))


def test_block_shows_in_reviews_with_source(site):
    write_feedback(site.settings.content_dir, "en", {"alice/simpleui": [GOOD]})
    write_feedback(site.settings.content_dir, "ja", {"alice/simpleui": ["読者に好評。"]})
    out = site.enable("ja").build()
    en = out.read("plugin/alice/simpleui.html")
    assert "What readers say elsewhere" in en and "Readers like it." in en
    assert 'href="https://www.mobileread.com/forums/showthread.php?t=1"' in en and "MobileRead, Mar 2026" in en
    assert en.index('id="reviews"') < en.index("Readers like it.") < en.index("Reviews on koplugins") < en.index("data-reviews>")
    ja = out.read("ja/plugin/alice/simpleui.html")
    assert "読者に好評。" in ja and "MobileRead, 2026年3月" in ja and "Readers like it." not in ja


def test_no_translation_means_no_block_not_english(site):
    from kop.i18n import strings
    write_feedback(site.settings.content_dir, "en", {"alice/simpleui": [GOOD]})
    ja = site.enable("ja").build().read("ja/plugin/alice/simpleui.html")
    assert "Readers like it." not in ja and strings("ja")["elsewhere_h"] not in ja


def test_no_feedback_no_block_but_reader_reviews_still_introduced(site):
    html = site.build().read("plugin/alice/simpleui.html")
    assert "What readers say elsewhere" not in html and "Reviews on koplugins" in html
    assert '"review_prompt"' in html


def test_feedback_text_is_escaped(site):
    write_feedback(site.settings.content_dir, "en", {"alice/simpleui": [{**GOOD, "text": "x <b>y</b>"}]})
    assert "<b>y</b>" not in site.build().read("plugin/alice/simpleui.html")


def _tab_state(html):
    """Tab order and which panel shows before the script runs, e.g. (['reviews', 'intro', 'versions'], 'reviews')."""
    import re
    order = re.findall(r'data-tab="([a-z]+)"', html)
    shown = [m.group(1) for m in re.finditer(r'<section id="([a-z]+)" data-panel="[a-z]+"([^>]*)>', html)
             if "hidden" not in m.group(2)]
    default = re.search(r'data-default-tab="([a-z]+)"', html).group(1)
    assert shown == [default]
    return order, default


def test_tabs_reviews_first_and_open_when_there_is_feedback(site):
    write_feedback(site.settings.content_dir, "en", {"alice/simpleui": [GOOD]})
    html = site.build().read("plugin/alice/simpleui.html")
    assert _tab_state(html) == (["reviews", "intro", "versions"], "reviews")
    assert ">Intro</a>" in html and ">Versions</a>" in html and "Overview" not in html and ">Changes<" not in html


def test_tabs_open_on_reviews_when_readers_reviewed_it(site):
    from kop.db import DB
    db = DB(site.settings.db_path)
    uid, _ = db.upsert_user("google", "s1")
    db.put_review(uid, "alice/simpleui", 5, "great", "en", "v1.0")
    assert _tab_state(site.build().read("plugin/alice/simpleui.html"))[1] == "reviews"


def test_tabs_open_on_intro_when_reviews_are_empty(site):
    out = site.enable("ja").build()
    assert _tab_state(out.read("plugin/alice/simpleui.html")) == (["reviews", "intro", "versions"], "intro")
    ja = out.read("ja/plugin/alice/simpleui.html")
    assert ">紹介</a>" in ja and ">バージョン</a>" in ja


def test_translation_left_in_english_is_rejected():
    msgs = validate_feedback({"en": {"a/b": [GOOD]}, "ja": {"a/b": ["Readers like it."]}}, DENY)
    assert any("feedback/ja.json: a/b: not translated" in m for m in msgs)


def test_feedback_text_cannot_name_banned_or_denied_sites():
    msgs = validate_feedback({"en": {"a/b": [{**GOOD, "text": "Works with z-lib.org books"},
                                             {**GOOD, "text": "The official KOReader plugin directory says so"}]}}, DENY)
    assert any("a/b: names a denied site z-lib.org" in m for m in msgs)
    assert any("a/b: banned text" in m for m in msgs)
