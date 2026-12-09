from kop.site.covers import SHADES, cover


def test_cover_is_stable_and_from_palette():
    a, b = cover("alice/simpleui", "simpleui"), cover("alice/simpleui", "simpleui")
    assert a == b and 164 <= a["height"] <= 184
    assert (a["style"] == "shade" and a["shade"] in SHADES) or (a["style"] == "outline" and a["shade"] is None)


def test_outlined_share_is_about_a_third():
    n = sum(cover(f"o/p{i}", "p")["style"] == "outline" for i in range(600))
    assert 150 < n < 250


def test_long_names_break_only_at_separators_and_shrink():
    c = cover("x/y", "koreader-telegram-bridge")
    assert c["title"] == "koreader-​telegram-​bridge" and c["title_size"] == 13
    assert cover("x/y", "SimpleUI")["title_size"] == 18
    assert cover("x/y", "Bookshelfs")["title_size"] == 16
    assert cover("x/y", "zen_os.plugin")["title"] == "zen_​os.​plugin"


def test_title_size_follows_the_longest_word():
    assert cover("x/y", "KiKomeScrubber")["title_size"] <= 12
    assert cover("x/y", "Reading Speed Inspector")["title_size"] == 18
    assert cover("x/y", "Sudoku")["title_size"] == 18
