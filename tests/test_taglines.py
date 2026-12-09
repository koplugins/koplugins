import json

from kop.content import check_content, is_latin, validate_taglines
from tests.helpers import DENY


def write_taglines(site, lang, mapping):
    p = site.settings.content_dir / "taglines" / f"{lang}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(mapping, ensure_ascii=False))


def test_tagline_order(site):
    site.add_plugin(node_id="W", owner="finlater", name="weread.koplugin", description="一款轻量、简约的微信读书插件")
    write_taglines(site, "ja", {"finlater/weread": "微信読書の本を KOReader で読める"})
    out = site.enable("ja").build()
    assert "微信読書の本を KOReader で読める" in out.read("ja/plugins.html")
    assert "一款轻量" not in out.read("plugins.html") and "一款轻量" not in out.read("ja/plugins.html")
    assert "A simpler home screen" in out.read("plugins.html")
    assert "A simpler home screen" not in out.read("ja/plugins.html")


def test_taglines_file_beats_github_text_in_english(site):
    write_taglines(site, "en", {"alice/simpleui": "A home screen and bottom bar for KOReader"})
    out = site.build()
    assert "A home screen and bottom bar for KOReader" in out.read("plugins.html")
    assert "A simpler home screen" not in out.read("plugins.html")
    cat = json.loads(out.read("api/v1/catalog.json"))["plugins"][0]
    assert cat["description"] == {"en": "A home screen and bottom bar for KOReader"}


def test_tagline_validation():
    assert validate_taglines({"a/b": "Fine line"}, "en", DENY) == []
    probs = validate_taglines({"a/b": "x" * 121, "c/d": "see example.com", "e/f": "<b>x</b>"}, "en", DENY)
    assert len(probs) == 3
    assert validate_taglines({"a/b": "あ" * 61}, "ja", DENY)


def test_check_content_reports_tagline_problems(tmp_settings):
    p = tmp_settings.content_dir / "taglines" / "en.json"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps({"a/b": "see https://x.y"}))
    assert any("taglines/en.json" in x and "a/b" in x for x in check_content(tmp_settings))


def test_is_latin():
    assert is_latin("A simpler home screen") and not is_latin("一款轻量的插件") and not is_latin("")


def test_display_names_used_everywhere(site):
    p = site.settings.content_dir / "names.json"
    p.write_text(json.dumps({"alice/simpleui": "SimpleUI"}))
    out = site.build()
    assert "<h1 data-external>SimpleUI</h1>" in out.read("plugin/alice/simpleui.html")
    assert ">SimpleUI</a>" in out.read("plugins.html")
    assert json.loads(out.read("api/v1/catalog.json"))["plugins"][0]["name"] == "SimpleUI"


def test_display_name_validation(tmp_settings):
    p = tmp_settings.content_dir / "names.json"
    p.write_text(json.dumps({"a/b": "x" * 41, "c/d": "<b>"}))
    assert len([x for x in check_content(tmp_settings) if "names.json" in x]) == 2


def test_empty_english_line_means_no_line_at_all(site):
    write_taglines(site, "en", {"alice/simpleui": ""})
    out = site.build()
    assert "A simpler home screen" not in out.read("plugins.html")
    assert "A simpler home screen" not in out.read("api/v1/catalog.json")


def test_empty_line_is_valid_but_blank_spaces_are_not():
    assert validate_taglines({"a/b": ""}, "en", DENY) == []
    assert validate_taglines({"a/b": "   "}, "en", DENY) == ["a/b: empty"]
