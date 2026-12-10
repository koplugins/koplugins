from kop.i18n import strings
from kop.site.build import sparkline_svg
from tests.helpers import make_plugin
from tests.content_helpers import EN_DOC, README

README_PHRASE = README.split(".")[0]
EN_FIRST_WORDS = EN_DOC["summary_md"][:40]


def test_plugin_page_noindex_until_summary(site):
    html = site.build().read("plugin/alice/simpleui.html")
    assert '<meta name="robots" content="noindex">' in html and "data-readme" in html
    html = site.with_en_doc(approved=True).build().read("plugin/alice/simpleui.html")
    assert "noindex" not in html and EN_FIRST_WORDS in html


def test_readme_text_never_in_html(site):
    assert README_PHRASE not in site.with_en_doc(approved=True).build().read("plugin/alice/simpleui.html")


def test_download_and_install_box(site):
    html = site.build().read("plugin/alice/simpleui.html")
    assert 'href="/download/alice/simpleui/v1.0"' in html and "simpleui.koplugin" in html
    assert strings("en")["install_kobo"].split("{folder}")[0].split(",")[0] in html


def test_author_credited_once(site):
    html = site.build().read("plugin/alice/simpleui.html")
    assert html.count('href="https://github.com/alice"') == 1 and "/author/" not in html


def test_translated_line_and_hreflang(site):
    out = site.with_en_doc(approved=True).with_ja_doc(current=True).enable("ja").build()
    ja = out.read("ja/plugin/alice/simpleui.html")
    assert strings("ja")["translated_from_english"] in ja and strings("ja")["unofficial"] in ja
    assert 'hreflang="en"' in ja and 'hreflang="ja"' in ja and 'hreflang="zh-TW"' not in ja
    assert '<html lang="ja">' in ja


def test_stale_translation_is_noindex(site):
    out = site.with_en_doc(approved=True).with_ja_doc(current=False).enable("ja").build()
    ja = out.read("ja/plugin/alice/simpleui.html")
    assert 'content="noindex"' in ja and strings("ja")["translated_from_english"] not in ja


def test_disabled_language_not_built(site):
    out = site.build()
    assert not out.exists("zh-tw/plugin/alice/simpleui.html") and not out.exists("ja/plugin/alice/simpleui.html")


def test_old_id_redirect_stub(site):
    html = site.with_old_id("alice/simple-ui-old", "alice/simpleui").build().read("plugin/alice/simple-ui-old.html")
    assert 'http-equiv="refresh"' in html and 'rel="canonical" href="https://koplugins.com/plugin/alice/simpleui"' in html
    assert '<meta name="kop-redirect">' in html


def test_hidden_plugin_has_no_page(site):
    assert not site.hide("alice/simpleui").build().exists("plugin/alice/simpleui.html")


def test_sidebar_provenance_credit_and_unmaintained_note(site):
    html = site.seed_build("alice/simpleui", "v1.0").unmaintained("alice/simpleui").build().read("plugin/alice/simpleui.html")
    assert "https://github.com/alice/simpleui.koplugin/releases/tag/v1.0" in html
    assert strings("en")["credit"] in html and strings("en")["no_longer_maintained"] in html


def test_no_fake_numbers(site):
    html = site.build().read("plugin/alice/simpleui.html")
    assert 'itemprop="ratingValue"' not in html and "★0" not in html and "0 downloads" not in html


def test_indexable_json_lists_only_indexable(site):
    out = site.with_en_doc(approved=True).build()
    assert "https://koplugins.com/plugin/alice/simpleui" in out.result.indexable["en"]
    assert "https://koplugins.com/plugin/alice/simpleui" in out.read("indexable.json")


def test_sparkline():
    assert sparkline_svg([]) == "" and sparkline_svg([0, 0]) == ""
    assert sparkline_svg([1, 3, 2]).startswith("<svg")


def test_unapproved_doc_facts_stay_off_pages_and_catalog(site):
    import json
    site.with_en_doc(approved=False, koreader_min="2026.03", tagline="Secret draft tagline")
    out = site.build()
    html = out.read("plugin/alice/simpleui.html") + out.read("plugins.html")
    assert "2026.03" not in html and "Secret draft tagline" not in html
    p = json.loads(out.read("api/v1/catalog.json"))["plugins"][0]
    assert p["koreader_min"] is None and p["description"] == {"en": "A simpler home screen"}


def test_github_text_does_not_trip_the_banned_word_check(site):
    from kop.site.check import check_site
    site.add_plugin(node_id="E", owner="bob", name="eclipse.koplugin", description="An Eclipse colour theme")
    from tests.content_helpers import page_doc, write_doc
    for name in ("catalog", "privacy", "terms", "contact"):
        write_doc(site.settings.content_dir, "page", name, "en", page_doc(name))
    out = site.build()
    assert not [p for p in check_site(out.out) if "banned" in p]


def test_one_download_is_singular(site):
    from kop.db import DB
    DB(site.settings.db_path).count_download("alice/simpleui", "2026-12-09", "h1")
    html = site.build().read("plugin/alice/simpleui.html")
    assert "1 download" in html and "1 downloads" not in html


def test_provenance_wording(site):
    from kop.hosting import HostingRules
    site.plugins = [make_plugin(latest_release=None)]
    from tests.helpers import seed_catalog
    seed_catalog(site.settings, site.plugins)
    site.seed_build("alice/simpleui", "2026-12-01-abc1234")
    html = site.build().read("plugin/alice/simpleui.html")
    assert "latest code" in html and "/commit/abc1234def" in html
    rules = HostingRules.load(site.settings.data_dir / "hosting.json")
    rules.opt_out("alice/simpleui")
    rules.save()
    html = site.build().read("plugin/alice/simpleui.html")
    assert strings("en")["provenance_github"] in html and "Packaged" not in html


def test_reviews_tab_headings_have_decorative_icons(site):
    import json
    point = {"text": "Readers like it.", "url": "https://github.com/alice/simpleui/issues/1", "where": "GitHub", "date": "2026-03"}

    def reviews_panel(html):
        part = html[html.index('<section id="reviews"'):]
        return part[:part.index("</section>")]

    plain = reviews_panel(site.build().read("plugin/alice/simpleui.html"))
    assert plain.count('<svg class="h-icon"') == 1  # "Reviews on koplugins" only
    (site.settings.content_dir / "feedback").mkdir(parents=True, exist_ok=True)
    (site.settings.content_dir / "feedback" / "en.json").write_text(json.dumps({"alice/simpleui": [point]}))
    panel = reviews_panel(site.build().read("plugin/alice/simpleui.html"))
    icons = [s for s in panel.split("<svg")[1:]]
    assert len(icons) == 2 and all('aria-hidden="true"' in s.split(">")[0] for s in icons)
