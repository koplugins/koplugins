import pytest

from kop.content import check_content, consistency, enabled_langs, indexable, load_content, source_sha, validate
from tests.content_helpers import EN_DOC, JA_DOC, README, README_12_WORDS, page_doc, write_doc
from tests.helpers import DENY


@pytest.fixture
def content_factory(tmp_path):
    def make(checked=None, plugin_en=None, plugin_ja=None):
        root = tmp_path / "content"
        for name in ("home", "install", "about"):
            write_doc(root, "page", name, "en", page_doc(name))
            for lang, ok in (checked or {}).items():
                write_doc(root, "page", name, lang, page_doc(name, lang, checked=ok, source_sha=source_sha(page_doc(name))))
        if plugin_en:
            write_doc(root, "plugin", "alice/simpleui", "en", plugin_en)
        if plugin_ja:
            write_doc(root, "plugin", "alice/simpleui", "ja", plugin_ja)
        return load_content(root)
    return make


def test_language_enabled_only_when_key_pages_checked(content_factory):
    c = content_factory(checked={"ja": True, "zh-tw": False})
    assert enabled_langs(c) == ["en", "ja"] and enabled_langs(c, include_drafts=True) == ["en", "ja", "zh-tw"]


def test_translation_indexable_only_when_current(content_factory):
    c = content_factory(plugin_en=EN_DOC | {"approved": True}, plugin_ja=JA_DOC | {"source_sha": source_sha(EN_DOC)})
    assert indexable(c, "plugin", "alice/simpleui", "en") and indexable(c, "plugin", "alice/simpleui", "ja")
    assert not indexable(c, "plugin", "alice/simpleui", "zh-tw")
    c = content_factory(plugin_en=EN_DOC | {"approved": True, "summary_md": "changed"},
                        plugin_ja=JA_DOC | {"source_sha": source_sha(EN_DOC)})
    assert not indexable(c, "plugin", "alice/simpleui", "ja")


def test_unapproved_english_not_indexable_except_drafts(content_factory):
    c = content_factory(plugin_en=EN_DOC | {"approved": False})
    assert not indexable(c, "plugin", "alice/simpleui", "en")
    assert indexable(c, "plugin", "alice/simpleui", "en", include_drafts=True)


def test_consistency_catches_changed_names_and_numbers():
    en = {"summary_md": "Copy `simpleui.koplugin` to koreader/plugins. Needs 2024.11."}
    assert consistency(en, {"summary_md": "`simpleui.koplugin` を koreader/plugins にコピー。2024.11 以降。"}) == []
    assert consistency(en, {"summary_md": "`simple.koplugin` を koreader/plugins にコピー。2024.10 以降。"})


def test_consistency_reports_stale_translation():
    assert any("out of date" in p for p in consistency(EN_DOC, JA_DOC | {"source_sha": "old"}))


def test_validate_rules():
    assert validate(EN_DOC | {"approved": True}, "plugin", "en", README, DENY) == []
    assert any("title" in e for e in validate(EN_DOC | {"title": "short", "approved": True}, "plugin", "en", README, DENY))
    assert any("README" in e for e in validate(EN_DOC | {"summary_md": EN_DOC["summary_md"] + " " + README_12_WORDS,
                                                         "approved": True}, "plugin", "en", README, DENY))
    assert any("words" in e for e in validate(EN_DOC | {"summary_md": "tiny", "approved": True}, "plugin", "en", None, DENY))
    assert any("banned" in e for e in validate(EN_DOC | {"summary_md": EN_DOC["summary_md"] + " Like Open VSX.",
                                                         "approved": True}, "plugin", "en", None, DENY))
    assert any("z-lib.org" in e for e in validate(EN_DOC | {"install_md": "see z-lib.org", "approved": True},
                                                  "plugin", "en", None, DENY))
    assert any("category" in e for e in validate(EN_DOC | {"category": "games", "approved": True}, "plugin", "en", None, DENY))
    assert validate(JA_DOC | {"source_sha": "x"}, "plugin", "ja", None, DENY) == []


def test_check_content_reports_problems(tmp_settings):
    write_doc(tmp_settings.content_dir, "plugin", "alice/simpleui", "en", EN_DOC | {"approved": True, "title": "short"})
    write_doc(tmp_settings.content_dir, "plugin", "alice/simpleui", "ja", JA_DOC | {"source_sha": "stale"})
    problems = check_content(tmp_settings)
    assert any("en.json" in p and "title" in p for p in problems)
    assert any("ja.json" in p and "out of date" in p for p in problems)


def test_unofficial_is_not_official():
    doc = EN_DOC | {"approved": True, "summary_md": EN_DOC["summary_md"] + " An unofficial KOReader plugin directory."}
    assert validate(doc, "plugin", "en", None, DENY) == []
    doc = EN_DOC | {"approved": True, "summary_md": EN_DOC["summary_md"] + " The official KOReader plugin directory."}
    assert any("banned" in e for e in validate(doc, "plugin", "en", None, DENY))


def test_placeholders_block_approval():
    doc = EN_DOC | {"summary_md": EN_DOC["summary_md"] + " Run by {{HANDLE}}."}
    assert validate(doc | {"approved": False}, "plugin", "en", None, DENY) == []
    assert any("placeholder" in e for e in validate(doc | {"approved": True}, "plugin", "en", None, DENY))
