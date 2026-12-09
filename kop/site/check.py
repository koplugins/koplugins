"""Health check for a built site. A build with problems never goes live."""

from __future__ import annotations

import html as htmllib
import re
from collections import defaultdict
from pathlib import Path

from kop.content import banned_in
from kop.i18n import HTML_LANG, TEXT_LIMITS, strings

LANG_OF = {v: k for k, v in HTML_LANG.items()}
SKIP_PREFIXES = ("/download/", "/api/", "/files/", "/static/")
README_RE = re.compile(r"<div[^>]*\bdata-readme\b[^>]*>(.*?)</div>", re.S)


def _target_exists(out: Path, href: str) -> bool:
    path = href.split("#", 1)[0].split("?", 1)[0]
    if path in ("", "/"):
        return (out / "index.html").exists()
    rel = path.strip("/")
    return any(c.is_file() for c in (out / rel, out / f"{rel}.html", out / rel / "index.html"))


def check_site(out: Path) -> list[str]:
    out = Path(out)
    errs: list[str] = []
    titles: dict[tuple[str, str], list[str]] = defaultdict(list)
    for f in sorted(out.rglob("*.html")):
        rel = str(f.relative_to(out))
        page = f.read_text(errors="ignore")
        if rel == "404.html" or '<meta name="kop-redirect">' in page:
            continue
        m = re.search(r'<html lang="([^"]+)"', page)
        lang = LANG_OF.get(m.group(1) if m else "en", "en")
        text = htmllib.unescape(re.sub(r"<[^>]+>", " ", page))
        if strings(lang)["unofficial"] not in htmllib.unescape(page):
            errs.append(f"{rel}: missing the unofficial line ({lang})")
        for href in re.findall(r'href="(/[^"]*)"', page):
            if not href.startswith(SKIP_PREFIXES) and not _target_exists(out, href):
                errs.append(f"{rel}: dead link {href}")
        h1 = len(re.findall(r"<h1[\s>]", page))
        if h1 != 1:
            errs.append(f"{rel}: has {h1} h1 headings, needs exactly 1")
        # banned wording is about our own text: skip <head> and anything marked as coming from GitHub
        ours = re.sub(r"<(\w+)[^>]*\bdata-external\b[^>]*>.*?</\1>", " ", page.split("</head>", 1)[-1], flags=re.S)
        ours = htmllib.unescape(re.sub(r"<[^>]+>", " ", ours)).lower()
        errs += [f"{rel}: banned text '{b}'" for b in banned_in(ours)]
        for body in README_RE.findall(page):
            if body.strip():
                errs.append(f"{rel}: README text in the page HTML")
        if '<meta name="robots" content="noindex">' in page:
            continue
        m = re.search(r"<title>(.*?)</title>", page, re.S)
        title = htmllib.unescape(m.group(1).strip()) if m else ""
        titles[(lang, title)].append(rel)
        m = re.search(r'<meta name="description" content="([^"]*)"', page)
        desc = htmllib.unescape(m.group(1)) if m else ""
        for name, value in (("title", title), ("description", desc)):
            lo, hi = TEXT_LIMITS[lang][name]
            if not lo <= len(value) <= hi:
                errs.append(f"{rel}: {name} is {len(value)} characters, needs {lo}-{hi}")
    errs += [f"duplicate title '{t}' ({lang}): {', '.join(fs)}" for (lang, t), fs in titles.items() if len(fs) > 1]
    return errs
