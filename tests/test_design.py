def test_home_has_a_shelf_of_six_covers(site):
    html = site.with_plugins(8).build().read("index.html")
    assert html.count('class="cover ') == 6


def test_rows_have_mini_covers(site):
    assert 'class="mini ' in site.build().read("plugins.html")


def test_fonts_are_self_hosted(site):
    out = site.build()
    css = out.read("static/style.css")
    for f in list(out.out.rglob("*.html")) + [out.out / "static" / "style.css"]:
        text = f.read_text()
        assert "fonts.googleapis.com" not in text and "fonts.gstatic.com" not in text, f
    fonts = out.out / "static" / "fonts"
    assert len(list(fonts.glob("*.woff2"))) >= 2 and (fonts / "OFL.txt").exists()
    assert "@font-face" in css and "Literata" in css


def test_cjk_font_stacks(site):
    css = site.build().read("static/style.css")
    assert "Hiragino Mincho ProN" in css and "Songti TC" in css
    assert ":lang(ja)" in css and ":lang(zh-Hant-TW)" in css


def test_dates_read_naturally(site):
    out = site.enable("ja").build()
    assert "1 Dec 2026" in out.read("plugins.html")
    assert "2026年12月1日" in out.read("ja/plugins.html")


def test_no_cover_also_has_the_shelf_class(site):
    import re
    html = site.with_plugins(8).build().read("index.html")
    for cls in re.findall(r'class="(cover [^"]*)"', html):
        assert "shelf" not in cls.split(), cls


def test_layout_rules_keep_long_names_inside_the_page(site):
    css = site.build().read("static/style.css")
    assert ".head-text, .row-body, .row-line { min-width: 0; }" in css
    assert "overflow-wrap: anywhere" in css.split(".row-name {", 1)[1].split("}", 1)[0]
    assert ".prose code { overflow-wrap: anywhere; }" in css


def test_focus_stays_visible_on_inverted_rows_and_dark_covers(site):
    css = site.build().read("static/style.css")
    assert ".plugin-row :focus-visible { outline: none; }" not in css
    assert ".plugin-row a:focus-visible { outline: 2px solid var(--paper);" in css
    assert "invert(" not in css


def test_search_matches_repo_names(site):
    import json
    (site.settings.content_dir / "names.json").write_text(json.dumps({"alice/simpleui": "SimpleUI"}))
    html = site.build().read("plugins.html")
    assert 'data-name="simpleui simpleui.koplugin alice/simpleui' in html


def test_denied_plugins_leave_the_known_list_too(site):
    from dataclasses import replace
    from tests.helpers import seed_catalog
    site.add_plugin(node_id="Z", owner="pirate", name="zlib.koplugin", stars=1)
    site.plugins = [replace(p, level="known") if p.id == "pirate/zlib" else p for p in site.plugins]
    seed_catalog(site.settings, site.plugins)
    (site.settings.data_dir / "denylist.json").write_text('{"repos": ["pirate/zlib.koplugin"], "domains": []}')
    assert "pirate/zlib" not in site.build().read("api/v1/known.json")


def test_wide_readme_content_cannot_widen_the_page(site):
    css = site.build().read("static/style.css")
    assert ".plugin-main, .sidebar { min-width: 0; }" in css
    assert ".readme table { display: block; overflow-x: auto; }" in css


def test_headings_use_the_light_display_cut(site):
    css = site.build().read("static/style.css")
    assert 'h1 { font-weight: 300; font-variation-settings: "opsz" 72;' in css
    assert "h2 { font-size: 24px; font-style: italic; font-weight: 400;" in css
