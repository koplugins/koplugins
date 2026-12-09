"""Render a plugin's README or release notes to safe HTML for our pages."""

from __future__ import annotations

import re

import markdown
import nh3

TAGS = {
    "a", "abbr", "b", "blockquote", "br", "code", "dd", "del", "details", "div", "dl", "dt", "em", "h1", "h2", "h3",
    "h4", "h5", "h6", "hr", "i", "img", "ins", "kbd", "li", "ol", "p", "pre", "s", "span", "strong", "sub",
    "summary", "sup", "table", "tbody", "td", "th", "thead", "tr", "ul",
}
ATTRIBUTES = {"a": {"href", "title"}, "img": {"src", "alt", "width", "height", "title"}, "td": {"align"}, "th": {"align"}}
URL_ATTR = re.compile(r'\b(src|href)=(["\'])(.*?)\2', re.I | re.S)
SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)


def _rewrite(html: str, owner: str, name: str, ref: str) -> str:
    def fix(m: re.Match) -> str:
        attr, quote, url = m.group(1), m.group(2), m.group(3).strip()
        if not url or url.startswith(("#", "//")) or SCHEME.match(url):
            return m.group(0)
        path = url.lstrip("/")
        while path.startswith("./"):
            path = path[2:]
        if attr.lower() == "src":
            new = f"https://raw.githubusercontent.com/{owner}/{name}/{ref}/{path}"
        else:
            new = f"https://github.com/{owner}/{name}/blob/{ref}/{path}"
        return f"{attr}={quote}{new}{quote}"

    return URL_ATTR.sub(fix, html)


def render_markdown(md: str, owner: str, name: str, ref: str) -> str:
    html = markdown.markdown(md or "", extensions=["fenced_code", "tables", "sane_lists"])
    return nh3.clean(_rewrite(html, owner, name, ref), tags=TAGS, attributes=ATTRIBUTES,
                     url_schemes={"http", "https"}, link_rel="nofollow noopener")
