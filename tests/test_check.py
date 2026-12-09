from kop.i18n import strings
from kop.site.check import check_site


def write_page(path, lang="en", title="A good title for a KOReader plugins page", desc="d" * 130,
               body="", h1=1, noindex=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    robots = '<meta name="robots" content="noindex">' if noindex else ""
    path.write_text(f'<!doctype html><html lang="{lang}"><head><title>{title}</title>'
                    f'<meta name="description" content="{desc}">{robots}</head><body>'
                    + "<h1>x</h1>" * h1 + body + "</body></html>")


def test_clean_page_passes(tmp_path):
    write_page(tmp_path / "index.html", body=strings("en")["unofficial"])
    assert check_site(tmp_path) == []


def test_check_flags_missing_unofficial_line_per_language(tmp_path):
    write_page(tmp_path / "ja" / "x.html", lang="ja", body=strings("en")["unofficial"])
    assert any("unofficial" in p for p in check_site(tmp_path))


def test_check_flags_filled_readme_and_dead_links(tmp_path):
    u = strings("en")["unofficial"]
    write_page(tmp_path / "a.html", body=u + '<div class="readme" data-readme>copied text</div><a href="/nope">x</a>')
    problems = check_site(tmp_path)
    assert any("README" in p for p in problems) and any("dead link /nope" in p for p in problems)


def test_api_download_and_static_links_not_checked(tmp_path):
    u = strings("en")["unofficial"]
    write_page(tmp_path / "a.html", body=u + '<a href="/download/a/b/v1">d</a><a href="/api/v1/x">a</a><a href="/files/x.zip">f</a>')
    assert check_site(tmp_path) == []


def test_h1_title_description_and_duplicates(tmp_path):
    u = strings("en")["unofficial"]
    write_page(tmp_path / "a.html", body=u, h1=2, title="short")
    write_page(tmp_path / "b.html", body=u, title="short")
    problems = check_site(tmp_path)
    assert any("h1" in p for p in problems) and any("title is 5" in p for p in problems)
    assert any("duplicate title" in p for p in problems)


def test_noindex_pages_skip_length_rules(tmp_path):
    write_page(tmp_path / "a.html", body=strings("en")["unofficial"], title="short", noindex=True)
    assert check_site(tmp_path) == []


def test_banned_words_and_redirect_stubs(tmp_path):
    write_page(tmp_path / "a.html", body=strings("en")["unofficial"] + " Built like Open VSX.")
    (tmp_path / "old.html").write_text('<html><head><meta name="kop-redirect"></head><body></body></html>')
    problems = check_site(tmp_path)
    assert any("banned" in p for p in problems) and not any("old.html" in p for p in problems)


def test_unofficial_wording_not_banned(tmp_path):
    write_page(tmp_path / "a.html", body=strings("en")["unofficial"] + " An unofficial KOReader plugin directory.")
    assert check_site(tmp_path) == []
