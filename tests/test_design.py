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
