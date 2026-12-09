import time

from kop.cache import FileCache
from kop.readme import render_markdown


def test_sanitizer_removes_scripts_and_handlers():
    html = render_markdown('<script>x()</script><img src="a.png" onerror="x()"><a href="javascript:x()">y</a>', "o", "n", "main")
    assert "<script" not in html and "onerror" not in html and "javascript:" not in html


def test_relative_urls_point_to_github():
    html = render_markdown("![s](docs/s.png) [g](docs/guide.md) [top](#install) [abs](https://x.test/a)", "o", "n", "v1")
    assert 'src="https://raw.githubusercontent.com/o/n/v1/docs/s.png"' in html
    assert 'href="https://github.com/o/n/blob/v1/docs/guide.md"' in html and 'rel="nofollow noopener"' in html
    assert 'href="#install"' in html and 'href="https://x.test/a"' in html


def test_root_relative_and_dot_paths():
    html = render_markdown("![a](./img/a.png) ![b](/img/b.png)", "o", "n", "main")
    assert "https://raw.githubusercontent.com/o/n/main/img/a.png" in html
    assert "https://raw.githubusercontent.com/o/n/main/img/b.png" in html


def test_tables_and_code_survive():
    html = render_markdown("| a | b |\n|---|---|\n| 1 | 2 |\n\n```lua\nprint(1)\n```", "o", "n", "main")
    assert "<table>" in html and "<code" in html


def test_file_cache_ttl(tmp_path, monkeypatch):
    c = FileCache(tmp_path, ttl_seconds=10)
    c.set("k", {"html": "x"})
    assert c.get("k") == {"html": "x"}
    real = time.time
    monkeypatch.setattr("kop.cache.time.time", lambda: real() + 11)
    assert c.get("k") is None
