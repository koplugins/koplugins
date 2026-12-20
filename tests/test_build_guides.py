"""Guides: articles under /guides/ (plugin cards placed by [[plugins: ...]] markers) and the /guides hub."""

import json
import re

from kop.content import source_sha, validate
from tests.content_helpers import JA_DOC, long_text, page_doc, write_doc

PATH = "/guides/best-koreader-plugins-for-new-users"
FILE = "guides/best-koreader-plugins-for-new-users.html"
MARKER = "[[plugins: alice/simpleui, bob/other, gone/missing]]"
BODY = long_text(200) + f"\n\n## A home screen\n\n{MARKER}\n\nMore text."


def guide_doc(lang="en", **extra):
    doc = page_doc("best", lang, body_md=BODY if lang == "en" else f"本文\n\n{MARKER}", **extra)
    if lang == "en":
        doc.update(path=PATH, guide=True, kind="picks", date="2026-12-17")
    return doc


def with_guide(site, approved=True, hub=True):
    site.add_plugin(node_id="B", owner="bob", name="other.koplugin", stars=5)
    write_doc(site.settings.content_dir, "page", "best", "en", guide_doc(approved=approved))
    if hub:
        write_doc(site.settings.content_dir, "page", "guides", "en", page_doc("guides"))
    return site


def card_ids(html):
    return [re.findall(r'class="row-name" href="([^"]+)"', block)
            for block in re.findall(r'<ul class="plugin-list picks">(.*?)</ul>', html, re.S)]


def jsonld(html):
    return json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))["@graph"]


def test_nothing_built_or_linked_without_approved_texts(site):
    out = with_guide(site, approved=False, hub=False).build()
    home = out.read("index.html")
    assert not out.exists(FILE) and not out.exists("guides.html")
    assert PATH not in home and 'href="/guides"' not in home


def test_markers_become_plugin_cards_and_unlisted_ids_are_skipped(site):
    html = with_guide(site).build().read(FILE)
    assert card_ids(html) == [["/plugin/alice/simpleui", "/plugin/bob/other"]]
    assert "[[plugins" not in html and "gone/missing" not in html and 'content="noindex"' not in html
    assert "Updated 17 Dec 2026" in html


def test_article_jsonld_has_breadcrumbs_through_guides_an_article_and_its_picks(site):
    graph = jsonld(with_guide(site).build().read(FILE))
    crumbs = [i["item"] for i in next(g for g in graph if g["@type"] == "BreadcrumbList")["itemListElement"]]
    assert crumbs == ["https://koplugins.com/", "https://koplugins.com/guides", "https://koplugins.com" + PATH]
    assert next(g for g in graph if g["@type"] == "Article")["datePublished"] == "2026-12-17"
    picks = next(g for g in graph if g["@type"] == "ItemList")["itemListElement"]
    assert [p["url"] for p in picks] == ["https://koplugins.com/plugin/alice/simpleui", "https://koplugins.com/plugin/bob/other"]


def test_hub_groups_guides_picks_first_then_how_to_and_the_nav_links_to_it(site):
    write_doc(site.settings.content_dir, "page", "install", "en",
              page_doc("install", guide=True, kind="howto", date="2026-12-20"))
    out = with_guide(site).build()
    hub = out.read("guides.html")
    assert re.findall(r'<li><a href="([^"]+)">', hub) == [PATH, "/install"]  # by group, not by date
    groups = hub.split("</article>", 1)[1]
    assert groups.index("Best plugins for") < groups.index(PATH) < groups.index("How to") < groups.index('href="/install"')
    assert 'href="/guides"' in out.read("index.html") and 'href="/guides"' in out.read(FILE)
    sitemap = out.read("sitemap-en.xml")
    assert "https://koplugins.com/guides<" in sitemap and "https://koplugins.com" + PATH in sitemap


def test_article_works_without_the_hub(site):
    out = with_guide(site, hub=False).build()
    html = out.read(FILE)
    assert not out.exists("guides.html") and 'href="/guides"' not in html
    crumbs = [i["item"] for i in next(g for g in jsonld(html) if g["@type"] == "BreadcrumbList")["itemListElement"]]
    assert crumbs == ["https://koplugins.com/", "https://koplugins.com" + PATH]


def test_home_page_points_new_users_to_the_guide(site):
    home = with_guide(site).build().read("index.html")
    assert f'<p class="hero-note"><a href="{PATH}">' in home


def test_guides_are_not_rendered_twice_and_other_pages_stay_put(site):
    out = with_guide(site).build()
    assert out.exists(FILE) and not out.exists("best.html") and not out.exists("guides/index.html")
    assert out.exists("install.html")


def test_translated_guide_is_indexable_with_translated_cards(site):
    with_guide(site).with_en_doc().with_ja_doc().enable("ja")
    write_doc(site.settings.content_dir, "page", "best", "ja",
              guide_doc("ja", checked=True, source_sha=source_sha(guide_doc())))
    out = site.build()
    ja = out.read("ja/" + FILE)
    assert 'content="noindex"' not in ja and JA_DOC["tagline"] in ja and "更新：2026年12月17日" in ja
    assert card_ids(ja) == [["/ja/plugin/alice/simpleui", "/ja/plugin/bob/other"]]
    assert 'hreflang="ja" href="https://koplugins.com/ja' + PATH + '"' in out.read("sitemap-en.xml")


def test_untranslated_language_falls_back_to_english_and_stays_out_of_google(site):
    out = with_guide(site).enable("ja").build()
    assert 'content="noindex"' in out.read("ja/" + FILE)


def test_a_guide_needs_a_date_and_a_kind():
    doc = guide_doc() | {"body_md": long_text(200)}
    assert validate(doc, "page", "en", None, {}) == []
    assert any("needs a date" in e for e in validate(doc | {"date": "Dec 17"}, "page", "en", None, {}))
    assert any("needs a kind" in e for e in validate(doc | {"kind": "essay"}, "page", "en", None, {}))


def test_plugin_pages_show_the_guides_that_feature_them(site):
    out = with_guide(site).build()
    assert f'<a href="{PATH}">Best</a>' in out.read("plugin/alice/simpleui.html")
    assert "Featured in" in out.read("plugin/bob/other.html")
    out = with_guide(site, approved=False).build()
    assert "Featured in" not in out.read("plugin/alice/simpleui.html")


def test_featured_in_links_stay_in_the_page_language(site):
    with_guide(site).with_en_doc().with_ja_doc().enable("ja")
    write_doc(site.settings.content_dir, "page", "best", "ja",
              guide_doc("ja", checked=True, source_sha=source_sha(guide_doc())))
    ja = site.build().read("ja/plugin/alice/simpleui.html")
    assert f'href="/ja{PATH}"' in ja


def with_install(site, date="2026-12-09"):
    write_doc(site.settings.content_dir, "page", "install", "en",
              page_doc("install", guide=True, kind="howto", date=date))
    return site


def test_hub_says_it_changed_when_its_newest_guide_did(site):
    out = with_guide(with_install(site)).build()  # guides dated 2026-12-09 and 2026-12-17
    hub = out.read("guides.html")
    page = next(g for g in jsonld(hub) if g["@type"] == "CollectionPage")
    assert page["dateModified"] == "2026-12-17"
    assert '<p class="dateline">Updated 17 Dec 2026</p>' in hub
    assert "<loc>https://koplugins.com/guides</loc><lastmod>2026-12-17</lastmod>" in out.read("sitemap-en.xml")


def test_hub_date_moves_when_its_own_text_changes_later(site):
    out = with_guide(site, hub=False)
    write_doc(site.settings.content_dir, "page", "guides", "en", page_doc("guides", date="2026-12-21"))
    hub = out.build().read("guides.html")
    assert next(g for g in jsonld(hub) if g["@type"] == "CollectionPage")["dateModified"] == "2026-12-21"


def test_dated_guide_outside_the_guides_folder_carries_its_date(site):
    out = with_guide(with_install(site)).build()
    html = out.read("install.html")
    article = next(g for g in jsonld(html) if g["@type"] == "Article")
    assert article["datePublished"] == article["dateModified"] == "2026-12-09"
    assert '<p class="dateline">Updated 9 Dec 2026</p>' in html
    assert "<loc>https://koplugins.com/install</loc><lastmod>2026-12-09</lastmod>" in out.read("sitemap-en.xml")
