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
