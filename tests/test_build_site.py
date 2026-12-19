import json

from kop.i18n import strings
from tests.content_helpers import page_doc, write_doc
from tests.helpers import make_plugin


def test_home_has_rows_tiles_and_website_jsonld(site):
    html = site.build().read("index.html")
    assert strings("en")["row_popular"] in html and '"WebSite"' in html
    assert 'href="/category/interface"' in html and 'href="/plugin/alice/simpleui"' in html


def test_browse_lists_every_listed_plugin(site):
    html = site.with_plugins(30).build().read("plugins.html")
    assert all(f"/plugin/owner{i}/plugin-number-{i}" in html for i in range(30))
    assert 'data-category="interface"' in html


def test_known_plugins_not_listed_but_in_known_json(site):
    site.add_plugin(node_id="K", owner="kim", name="tiny.koplugin", stars=1)
    from dataclasses import replace
    site.plugins = [replace(p, level="known") if p.id == "kim/tiny" else p for p in site.plugins]
    from tests.helpers import seed_catalog
    seed_catalog(site.settings, site.plugins)
    out = site.build()
    assert "/plugin/kim/tiny" not in out.read("plugins.html") and not out.exists("plugin/kim/tiny.html")
    known = json.loads(out.read("api/v1/known.json"))["plugins"]
    assert [k["id"] for k in known] == ["kim/tiny"] and known[0]["repo"] == "kim/tiny.koplugin"


def test_sitemap_only_indexable_with_alternates(site):
    site.add_plugin(node_id="B", owner="bob", name="other.koplugin")
    out = site.with_en_doc(approved=True).with_ja_doc(current=True).enable("ja").build()
    en = out.read("sitemap-en.xml")
    assert "https://koplugins.com/plugin/alice/simpleui" in en and "/plugin/bob/other" not in en
    assert 'hreflang="ja" href="https://koplugins.com/ja/plugin/alice/simpleui"' in en
    index = out.read("sitemap.xml")
    assert "sitemap-en.xml" in index and "sitemap-ja.xml" in index and "sitemap-zh-tw.xml" not in index


def test_catalog_fields(site):
    p = json.loads(site.build().read("api/v1/catalog.json"))["plugins"][0]
    assert set(p) >= {"id", "name", "author", "category", "description", "folder", "version", "sha256", "size",
                      "download_url", "hosted", "github_url", "license", "works_on", "koreader_min", "rating",
                      "downloads", "updated", "maintained", "page_url"}
    assert p["sha256"] is None and p["download_url"] == "/download/alice/simpleui/v1.0" and p["hosted"] is True
    assert p["description"] == {"en": "A simpler home screen"}


def test_catalog_has_checksum_once_built_and_credit(site):
    body = json.loads(site.seed_build("alice/simpleui", "v1.0").build().read("api/v1/catalog.json"))
    assert body["plugins"][0]["sha256"] == "c" * 64 and body["credit"].startswith("Discovery rule adapted")


def test_robots_llms_and_static(site):
    out = site.with_en_doc(approved=True).build()
    assert "Sitemap: https://koplugins.com/sitemap.xml" in out.read("robots.txt")
    assert "Disallow: /download/" in out.read("robots.txt")
    assert "https://koplugins.com/plugin/alice/simpleui" in out.read("llms.txt")
    assert out.exists("404.html")


def test_category_page_counts(site):
    out = site.with_plugins(3).build()
    cat = out.read("category/interface.html")
    assert all(f"/plugin/owner{i}/plugin-number-{i}" in cat for i in range(3))
    assert 'data-count="3"' in out.read("index.html")


def test_launch_pages_rendered_and_untranslated_fall_back_noindex(site):
    write_doc(site.settings.content_dir, "page", "privacy", "en", page_doc("privacy"))
    out = site.enable("ja").build()
    assert out.exists("privacy.html") and out.exists("install.html") and out.exists("ja/install.html")
    ja_privacy = out.read("ja/privacy.html")
    assert 'content="noindex"' in ja_privacy and '<html lang="ja">' in ja_privacy
    assert 'content="noindex"' not in out.read("install.html")


def test_home_noindex_until_doc_approved(site):
    write_doc(site.settings.content_dir, "page", "home", "en", page_doc("home", approved=False))
    assert 'content="noindex"' in site.build().read("index.html")
    write_doc(site.settings.content_dir, "page", "home", "en", page_doc("home", approved=True))
    html = site.build().read("index.html")
    assert 'content="noindex"' not in html and 'hreflang="en"' in html


def test_browse_noindex_without_doc(site):
    assert 'content="noindex"' in site.build().read("plugins.html")
    write_doc(site.settings.content_dir, "page", "plugins", "en", page_doc("plugins"))
    assert 'content="noindex"' not in site.build().read("plugins.html")


def test_unapproved_launch_pages_and_home_text_not_published(site):
    write_doc(site.settings.content_dir, "page", "privacy", "en", page_doc("privacy", approved=False))
    write_doc(site.settings.content_dir, "page", "home", "en", page_doc("home", approved=False, body_md="DRAFT HOME TEXT"))
    out = site.build()
    assert not out.exists("privacy.html") and "DRAFT HOME TEXT" not in out.read("index.html")
    assert site.build(include_drafts=True).exists("privacy.html")


def test_build_refuses_without_a_catalog(site):
    import pytest
    (site.settings.data_dir / "catalog.json").unlink()
    with pytest.raises(FileNotFoundError):
        site.build()


def test_denylisted_plugin_is_not_built_even_before_the_next_crawl(site):
    site.add_plugin(node_id="P", owner="pirate", name="shadow.koplugin")
    (site.settings.data_dir / "denylist.json").write_text('{"repos": ["pirate/shadow.koplugin"], "domains": []}')
    out = site.build()
    assert not out.exists("plugin/pirate/shadow.html") and "/plugin/pirate/shadow" not in out.read("plugins.html")
    assert "pirate/shadow" not in out.read("api/v1/catalog.json")


def test_untranslated_home_and_browse_use_localized_headings_not_english(site):
    write_doc(site.settings.content_dir, "page", "plugins", "en", page_doc("plugins", h1="All the plugins", body_md="English body " * 40))
    out = site.enable("ja").build()
    ja = out.read("ja/plugins.html")
    assert strings("ja")["browse_h1"] in ja and "All the plugins" not in ja and "English body" not in ja


def test_plugin_kept_off_home_still_has_its_page_and_listing(site):
    (site.settings.content_dir / "home.json").write_text('{"not_on_home": ["alice/simpleui"]}')
    out = site.build()
    assert "/plugin/alice/simpleui" not in out.read("index.html")
    assert "/plugin/alice/simpleui" in out.read("plugins.html") and out.exists("plugin/alice/simpleui.html")


def test_home_json_is_checked(tmp_settings):
    from kop.content import check_content
    tmp_settings.content_dir.mkdir(parents=True, exist_ok=True)
    (tmp_settings.content_dir / "home.json").write_text('{"not_on_home": "alice/simpleui"}')
    assert any(p.startswith("home.json:") for p in check_content(tmp_settings))


def test_links_inside_page_text_stay_in_the_page_language(site):
    body = "See [how to install](/install), [the API](/api/v1/catalog.json) and [GitHub](https://github.com). " + "Word " * 400
    write_doc(site.settings.content_dir, "page", "about", "en", page_doc("about", body_md=body))
    out = site.enable("ja").build()
    ja = out.read("ja/about.html")
    assert '<a href="/ja/install">how to install</a>' in ja
    assert '<a href="/api/v1/catalog.json">the API</a>' in ja and '<a href="https://github.com">GitHub</a>' in ja
    assert '<a href="/install">how to install</a>' in out.read("about.html")


def test_no_cookie_banner_and_analytics_id_is_in_every_page(site):
    from dataclasses import replace
    site.settings = replace(site.settings, ga_id="G-TEST123")
    html = site.build().read("index.html")
    assert "data-consent" not in html and "consent" not in html.lower()
    assert 'data-ga-id="G-TEST123"' in html
    assert "googletagmanager.com" not in html  # the script itself is added by script.js, never inlined


def test_ahrefs_analytics_key_is_in_every_page_but_script_is_not_inlined(site):
    from dataclasses import replace
    site.settings = replace(site.settings, ahrefs_key="TESTKEY123")
    html = site.build().read("index.html")
    assert 'data-ahrefs-key="TESTKEY123"' in html
    assert "analytics.ahrefs.com" not in html  # added by script.js, same as Google Analytics


def test_no_ahrefs_attribute_without_a_key(site):
    assert "data-ahrefs-key" not in site.build().read("index.html")
