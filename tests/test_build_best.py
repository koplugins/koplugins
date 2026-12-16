"""The /best-koreader-plugins guide: approved editors' text with plugin cards placed by [[plugins: ...]] markers."""

import json
import re

from kop.content import source_sha
from tests.content_helpers import EN_DOC, JA_DOC, long_text, page_doc, write_doc

PATH = "/best-koreader-plugins"
BODY = long_text(200) + "\n\n## A home screen\n\n[[plugins: alice/simpleui, bob/other, gone/missing]]\n\nMore text."


def best_doc(lang="en", **extra):
    doc = page_doc("best", lang, body_md=BODY if lang == "en" else "本文\n\n[[plugins: alice/simpleui, bob/other, gone/missing]]",
                   **extra)
    if lang == "en":
        doc["path"] = PATH
    return doc


def with_guide(site, approved=True):
    site.add_plugin(node_id="B", owner="bob", name="other.koplugin", stars=5)
    write_doc(site.settings.content_dir, "page", "best", "en", best_doc(approved=approved))
    return site


def card_ids(html):
    return [re.findall(r'class="row-name" href="([^"]+)"', block)
            for block in re.findall(r'<ul class="plugin-list picks">(.*?)</ul>', html, re.S)]


def test_not_built_and_not_linked_without_an_approved_text(site):
    out = site.build()
    assert not out.exists("best-koreader-plugins.html") and PATH not in out.read("index.html")
    out = with_guide(site, approved=False).build()
    assert not out.exists("best-koreader-plugins.html") and PATH not in out.read("index.html")


def test_markers_become_plugin_cards_and_unlisted_ids_are_skipped(site):
    html = with_guide(site).build().read("best-koreader-plugins.html")
    assert card_ids(html) == [["/plugin/alice/simpleui", "/plugin/bob/other"]]
    assert "[[plugins" not in html and "gone/missing" not in html
    assert 'content="noindex"' not in html


def test_itemlist_jsonld_nav_link_and_sitemap(site):
    out = with_guide(site).build()
    html = out.read("best-koreader-plugins.html")
    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))["@graph"]
    items = next(g for g in graph if g["@type"] == "ItemList")["itemListElement"]
    assert [(i["position"], i["url"]) for i in items] == [(1, "https://koplugins.com/plugin/alice/simpleui"),
                                                          (2, "https://koplugins.com/plugin/bob/other")]
    assert any(g["@type"] == "BreadcrumbList" for g in graph)
    assert f'href="{PATH}"' in out.read("index.html")
    assert "https://koplugins.com" + PATH in out.read("sitemap-en.xml")


def test_launch_pages_do_not_render_it_a_second_time(site):
    out = with_guide(site).build()
    assert out.exists("best-koreader-plugins.html") and not out.exists("best.html")


def test_translated_guide_is_indexable_with_translated_cards(site):
    with_guide(site).with_en_doc().with_ja_doc().enable("ja")
    write_doc(site.settings.content_dir, "page", "best", "ja",
              best_doc("ja", checked=True, source_sha=source_sha(best_doc())))
    out = site.build()
    ja = out.read("ja/best-koreader-plugins.html")
    assert 'content="noindex"' not in ja and JA_DOC["tagline"] in ja
    assert card_ids(ja) == [["/ja/plugin/alice/simpleui", "/ja/plugin/bob/other"]]
    assert 'hreflang="ja" href="https://koplugins.com/ja/best-koreader-plugins"' in out.read("sitemap-en.xml")


def test_untranslated_language_falls_back_to_english_and_stays_out_of_google(site):
    out = with_guide(site).enable("ja").build()
    assert 'content="noindex"' in out.read("ja/best-koreader-plugins.html")
