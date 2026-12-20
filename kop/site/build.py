"""Render the whole site, in every enabled language, into a folder of static files."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import markdown
from jinja2 import Environment, FileSystemLoader, select_autoescape
from xml.sax.saxutils import escape

from kop.catalog import read_catalog
from kop.categories import CATEGORIES
from kop.config import Settings
from kop.content import Content, enabled_langs, indexable, load_content
from kop.db import DB, Rating
from kop.hosting import HostingRules
from kop.i18n import HREFLANG, HTML_LANG, SITE, prefix, strings
from kop.ids import IdRegistry
from kop.models import Plugin
from kop.site.covers import cover
from kop.site.data import home_rows, pick_feedback, pick_name, pick_tagline, public_catalog, public_known

HERE = Path(__file__).parent
SIMILAR = 5
JS_KEYS = ["readme_loading", "read_on_github", "changes_loading", "changes_none", "reviews_none", "review_write",
           "review_edit", "review_delete", "review_your_rating", "review_placeholder", "review_submit",
           "review_display_name", "review_owner_reply", "review_error", "review_delete_account", "reviews_count",
           "sign_in_google", "sign_out", "no_results", "known_heading", "known_note", "review_prompt"]


@dataclass
class BuildResult:
    pages: list[str] = field(default_factory=list)
    indexable: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class Data:
    settings: Settings
    now: datetime
    plugins: list[Plugin]           # listed, not hidden
    known: list[Plugin]
    rules: HostingRules
    content: Content
    langs: list[str]
    ratings: dict[str, Rating]
    downloads: dict[str, int]
    weekly: dict[str, list[int]]
    builds: dict[str, list[dict]]
    old_ids: dict[str, str]
    include_drafts: bool


NOT_PAGES = ("/api/", "/download/", "/static/", "/auth/")
NEW_USERS_GUIDE = "best"  # content/pages/best: the guide the home page points new users to
GUIDES_PREFIX = "/guides/"
MARKER_RE = re.compile(r"\[\[plugins:([^\]]*)\]\]")
GUIDE_KINDS = ("picks", "howto")  # hub groups, in this order
PICKS_RE = re.compile(r"<p>\[\[plugins:([^\]]*)\]\]</p>")  # a paragraph that is only [[plugins: a/b, c/d]]


def md(text: str | None, lang: str = "en") -> str:
    """Markdown to HTML. Links to our own pages ('/install') get the page's language prefix ('/ja/install')."""
    html = markdown.markdown(text or "", extensions=["fenced_code", "tables", "sane_lists"])
    if lang == "en":
        return html
    def localize(m: re.Match) -> str:
        path = m.group(1)
        return m.group(0) if path.startswith(NOT_PAGES) else f'href="{lang_path(lang, path)}"'
    return re.sub(r'href="(/(?!/)[^"]*)"', localize, html)


def is_guide_article(en_doc: dict) -> bool:
    return bool(en_doc.get("guide")) and en_doc.get("path", "").startswith(GUIDES_PREFIX)


def sparkline_svg(weeks: list[int]) -> str:
    if not weeks or not any(weeks):
        return ""
    w, h, top = 120, 28, max(weeks)
    step = w / max(len(weeks) - 1, 1)
    pts = " ".join(f"{i * step:.1f},{h - 2 - (v / top) * (h - 4):.1f}" for i, v in enumerate(weeks))
    return (f'<svg class="spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-hidden="true">'
            f'<polyline fill="none" stroke="currentColor" stroke-width="2" points="{pts}"/></svg>')


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fmt_date(iso: str, lang: str) -> str:
    """'2026-12-09' -> '9 Dec 2026' in English, '2026年12月9日' in Japanese and Chinese."""
    if not iso or len(iso) < 10:
        return iso or ""
    y, m, d = int(iso[:4]), int(iso[5:7]), int(iso[8:10])
    return f"{d} {MONTHS[m - 1]} {y}" if lang == "en" else f"{y}年{m}月{d}日"


def article_ld(headline: str, lang: str, date: str) -> dict:
    """schema.org Article for a guide; the guide's date is both when it was published and when it last changed."""
    return {"@type": "Article", "headline": headline, "inLanguage": HREFLANG[lang],
            "datePublished": date, "dateModified": date,
            "publisher": {"@type": "Organization", "name": "koplugins", "url": SITE}}


def fmt_month(ym: str, lang: str) -> str:
    """'2026-03' -> 'Mar 2026' in English, '2026年3月' in Japanese and Chinese."""
    y, m = int(ym[:4]), int(ym[5:7])
    return f"{MONTHS[m - 1]} {y}" if lang == "en" else f"{y}年{m}月"


def lang_path(lang: str, path: str) -> str:
    """'/' -> '/' or '/ja/'; '/plugin/a/b' -> '/ja/plugin/a/b'."""
    return (prefix(lang) + "/") if path == "/" else prefix(lang) + path


class Builder:
    def __init__(self, data: Data, out: Path):
        self.d, self.out = data, out
        self.env = Environment(loader=FileSystemLoader(HERE / "templates"), autoescape=select_autoescape(["html"]))
        self.result = BuildResult(indexable={lang: [] for lang in data.langs})
        self.alts: dict[str, dict] = {}
        self.lastmod: dict[str, str] = {}
        static = HERE / "static"
        files = sorted(static.iterdir()) if static.exists() else []
        self.static_v = hashlib.sha256(b"".join(f.read_bytes() for f in files if f.is_file())).hexdigest()[:10]
        # Guides: approved page docs marked "guide": true. Those under /guides/ get the guide template;
        # the hub at /guides lists them all (the install guide too). Links appear only once a page is published.
        self.guides = [(name, doc) for name in data.content.keys("page")
                       if (doc := self.doc_for("page", name, "en")) and doc.get("guide") and doc.get("path")]
        self.guides.sort(key=lambda g: (g[1].get("date", ""), g[0]), reverse=True)
        hub = self.doc_for("page", "guides", "en")
        self.guides_path = hub.get("path") if hub else None
        # plugin id -> guides whose cards show it, for the "Featured in" line on plugin pages
        self.featured: dict[str, list[str]] = {}
        for name, doc in self.guides:
            if is_guide_article(doc):
                text = (doc.get("intro_md") or "") + "\n" + (doc.get("body_md") or "")
                for group in MARKER_RE.findall(text):
                    for pid in (i.strip() for i in group.split(",")):
                        if pid and name not in self.featured.setdefault(pid, []):
                            self.featured[pid].append(name)
        new_users = dict(self.guides).get(NEW_USERS_GUIDE)
        self.new_users_path = new_users["path"] if new_users else None

    # -- helpers ------------------------------------------------------------

    def common(self, lang: str) -> dict:
        t = strings(lang)
        return {"lang": lang, "html_lang": HTML_LANG[lang], "t": t, "prefix": prefix(lang), "langs": self.d.langs,
                "lang_names": {lg: strings(lg)["lang_name"] for lg in self.d.langs}, "static_v": self.static_v,
                "ga_id": self.d.settings.ga_id, "ahrefs_key": self.d.settings.ahrefs_key,
                "year": self.d.now.year, "guides_path": self.guides_path,
                "new_users_path": self.new_users_path,
                "downloads_text": lambda n, t=t: t["downloads_one" if n == 1 else "downloads_other"].format(n=n),
                "date_text": lambda iso, lang=lang: fmt_date(iso, lang),
                "total": len(self.d.plugins),
                "i18n_json": json.dumps({"prefix": prefix(lang), "lang": lang, **{k: t[k] for k in JS_KEYS}},
                                        ensure_ascii=False).replace("</", "<\\/")}

    def write(self, template: str, path: str, lang: str, page: dict, **ctx) -> None:
        """path is the language-neutral path, e.g. / or /plugin/a/b; page has title, description, noindex, alternates."""
        full = lang_path(lang, path)
        page = {"canonical": SITE + full, "alternates": {}, "noindex": False, "jsonld": "", **page}
        page["switch"] = {lg: lang_path(lg, path) for lg in self.d.langs}
        html = self.env.get_template(template).render(page=page, **self.common(lang), **ctx)
        target = self.out / (full.strip("/") + "/index.html" if full.endswith("/") else full.lstrip("/") + ".html")
        target = self.out / "index.html" if full == "/" else target
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html)
        self.result.pages.append(str(target.relative_to(self.out)))
        if not page["noindex"] and not page.get("redirect"):
            self.result.indexable[lang].append(SITE + full)
            self.alts[SITE + full] = page["alternates"]
            self.lastmod[SITE + full] = page.get("lastmod") or self.d.now.date().isoformat()

    def alternates(self, kind: str, key: str, path: str) -> dict:
        alts = {}
        for lg in self.d.langs:
            if indexable(self.d.content, kind, key, lg, self.d.include_drafts):
                alts[HREFLANG[lg]] = SITE + lang_path(lg, path)
        if "en" in alts:
            alts["x-default"] = alts["en"]
        return alts

    def jsonld(self, crumbs: list[tuple[str, str]], faq: list[dict] | None = None, extra: list[dict] | None = None) -> str:
        graph = list(extra or [])
        if crumbs:
            graph.append({"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]})
        if faq:
            graph.append({"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}} for f in faq]})
        if not graph:
            return ""
        return json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")

    def doc_for(self, kind: str, key: str, lang: str) -> dict | None:
        if not indexable(self.d.content, kind, key, lang, self.d.include_drafts):
            return None
        return self.d.content.get(kind, key, lang)

    def view(self, p: Plugin, lang: str) -> dict:
        """Everything a plugin row or page needs, in one language."""
        d, t = self.d, strings(lang)
        builds = d.builds.get(p.id, [])
        served = d.rules.served_version(p)
        current = next((b for b in builds if b["version"] == served), None)
        en_doc = self.doc_for("plugin", p.id, "en") or {}  # facts only from approved docs
        doc = self.doc_for("plugin", p.id, lang)
        rating = d.ratings.get(p.id)
        det = p.details
        mode = d.rules.mode(p)
        is_release = det.latest_release is not None
        if is_release:
            release_url = f"{det.url}/releases/tag/{served}"
        else:
            release_url = f"{det.url}/commit/{det.head_oid}" if det.head_oid else f"{det.url}/tree/{det.default_branch}"
        if mode == "github":
            provenance = t["provenance_github"]
        elif current:
            key = "provenance" if is_release else "provenance_branch"
            provenance = t[key].format(version=served, date=current["built_at"][:10], sha=current["sha256"][:12] + "…")
        else:
            provenance = t["provenance_pending"].format(version=served) if is_release else t["provenance_branch_pending"]
        name = pick_name(d.content, p)
        return {
            "id": p.id, "name": name, "repo": det.name, "url": prefix(lang) + f"/plugin/{p.id}",
            "tagline": pick_tagline(d.content, p, lang, d.include_drafts),
            "author_login": det.owner, "author_url": f"https://github.com/{det.owner}",
            "folder": current["folder"] if current else p.folder, "version": served,
            "versions": [{"version": b["version"], "date": b["built_at"][:10], "sha256": b["sha256"], "size": b["size"],
                          "download_url": f"/download/{p.id}/{b['version']}"} for b in builds],
            "rating": rating if rating and rating.count > 0 else None,
            "downloads": d.downloads.get(p.id, 0), "weekly_svg": sparkline_svg(d.weekly.get(p.id, [])),
            "category": p.category, "category_label": t.get(f"cat_{p.category}", p.category),
            "category_url": prefix(lang) + f"/category/{p.category}",
            "license": det.license, "works_on": en_doc.get("works_on") or "any",
            "koreader_min": en_doc.get("koreader_min"), "cjk": en_doc.get("cjk"),
            "mode": d.rules.mode(p), "download_url": f"/download/{p.id}/{served}",
            "github_url": det.url, "issues_url": f"{det.url}/issues", "release_url": release_url,
            "provenance": provenance, "maintained": p.maintained, "stars": det.stars,
            "stars_text": f"{det.stars:,}", "cover": cover(p.id, name),
            "updated": det.pushed_at[:10], "created": det.created_at[:10],
        }

    # -- pages --------------------------------------------------------------

    def plugin_pages(self) -> None:
        d = self.d
        by_cat: dict[str, list[Plugin]] = {}
        for p in d.plugins:
            by_cat.setdefault(p.category, []).append(p)
        for lang in d.langs:
            t = strings(lang)
            for p in d.plugins:
                v = self.view(p, lang)
                doc = self.doc_for("plugin", p.id, lang)
                path = f"/plugin/{p.id}"
                similar = sorted((q for q in by_cat.get(p.category, []) if q.id != p.id),
                                 key=lambda q: (-d.downloads.get(q.id, 0), -q.details.stars))[:SIMILAR]
                page = {
                    "lastmod": max(p.details.pushed_at[:10], v["updated"]),
                    "title": (doc or {}).get("title") or t["plugin_title_fallback"].format(name=v["name"]),
                    "description": (doc or {}).get("description") or t["plugin_description_fallback"].format(name=v["name"]),
                    "noindex": doc is None,
                    "alternates": self.alternates("plugin", p.id, path) if doc else {},
                    "jsonld": self.jsonld(
                        [(t["breadcrumb_home"], SITE + lang_path(lang, "/")),
                         (v["category_label"], SITE + v["category_url"]), (v["name"], SITE + v["url"])],
                        (doc or {}).get("faq")),
                }
                featured = [{"title": (g := self.page_text(name, lang)[0]).get("h1") or g["title"],
                             "url": lang_path(lang, dict(self.guides)[name]["path"])}
                            for name in self.featured.get(p.id, [])]
                self.write("plugin.html", path, lang, page, p=v, doc=doc, featured=featured,
                           summary_html=md((doc or {}).get("summary_md"), lang), install_html=md((doc or {}).get("install_md"), lang),
                           similar=[self.view(q, lang) for q in similar],
                           feedback=[{**pt, "date_text": fmt_month(pt["date"], lang)}
                                     for pt in pick_feedback(d.content, p.id, lang)])

    def redirects(self) -> None:
        live = {p.id for p in self.d.plugins}
        for old, new in self.d.old_ids.items():
            if new not in live or old in live:
                continue
            for lang in self.d.langs:
                target = SITE + prefix(lang) + f"/plugin/{new}"
                self.write("redirect.html", f"/plugin/{old}", lang,
                           {"title": "Moved", "description": "", "noindex": True, "redirect": target, "canonical": target})


    def page_text(self, name: str, lang: str, english_fallback: bool = True) -> tuple[dict, bool]:
        """The doc to show for a content page in this language, and whether it must stay out of Google.
        Home and browse pass english_fallback=False: their built-in headings are translated, English prose isn't."""
        doc = self.doc_for("page", name, lang)
        if doc is not None:
            return doc, False
        if lang != "en" and not english_fallback:
            return {}, True
        return (self.doc_for("page", name, "en") or {}), True  # approved English, else nothing

    def counts(self) -> Counter:
        return Counter(p.category for p in self.d.plugins)

    def tiles(self, lang: str) -> list[dict]:
        t, counts = strings(lang), self.counts()
        return [{"key": k, "label": t[f"cat_{k}"], "count": counts[k], "url": prefix(lang) + f"/category/{k}"}
                for k in CATEGORIES if counts[k]]

    def home_pages(self) -> None:
        d = self.d
        rows = home_rows(d.plugins, d.ratings, d.downloads, d.content.not_on_home)
        for lang in d.langs:
            t = strings(lang)
            doc, noindex = self.page_text("home", lang, english_fallback=False)
            page = {
                "title": doc.get("title") or t["home_title_fallback"],
                "description": doc.get("description") or t["home_description_fallback"],
                "noindex": noindex,
                "alternates": {} if noindex else self.alternates("page", "home", "/"),
                "jsonld": self.jsonld([], doc.get("faq"), [{"@type": "WebSite", "name": "koplugins",
                                                            "url": SITE + lang_path(lang, "/")}]),
            }
            shelf_key = next(iter(rows))
            self.write("home.html", "/", lang, page, doc=doc, h1=doc.get("h1") or t["home_h1_fallback"],
                       body_html=md(doc.get("body_md"), lang), tiles=self.tiles(lang), shelf_key=shelf_key,
                       shelf=[self.view(p, lang) for p in rows[shelf_key][:6]],
                       rows=[(key, [self.view(p, lang) for p in plugins]) for key, plugins in rows.items()
                             if plugins and key != shelf_key])

    def browse_pages(self) -> None:
        d = self.d
        ordered = sorted(d.plugins, key=lambda p: (-p.details.stars, p.id))
        for lang in d.langs:
            t = strings(lang)
            doc, noindex = self.page_text("plugins", lang, english_fallback=False)
            page = {"title": doc.get("title") or t["browse_title"],
                    "description": doc.get("description") or t["browse_description"],
                    "noindex": noindex,
                    "alternates": {} if noindex else self.alternates("page", "plugins", "/plugins")}
            self.write("browse.html", "/plugins", lang, page, h1=doc.get("h1") or t["browse_h1"],
                       body_html=md(doc.get("body_md"), lang), tiles=self.tiles(lang),
                       views=[self.view(p, lang) for p in ordered])

    def category_pages(self) -> None:
        d = self.d
        for key in CATEGORIES:
            members = sorted((p for p in d.plugins if p.category == key), key=lambda p: (-p.details.stars, p.id))
            if not members:
                continue
            for lang in d.langs:
                t = strings(lang)
                label = t[f"cat_{key}"]
                doc = self.doc_for("category", key, lang)
                path = f"/category/{key}"
                page = {"title": (doc or {}).get("title") or t["category_title_fallback"].format(category=label),
                        "description": (doc or {}).get("description")
                        or t["category_description_fallback"].format(category=label),
                        "noindex": doc is None,
                        "alternates": self.alternates("category", key, path) if doc else {},
                        "jsonld": self.jsonld([(t["breadcrumb_home"], SITE + lang_path(lang, "/")),
                                               (label, SITE + lang_path(lang, path))], (doc or {}).get("faq"))}
                self.write("category.html", path, lang, page, doc=doc, h1=(doc or {}).get("h1") or label,
                           intro_html=md((doc or {}).get("intro_md"), lang), views=[self.view(p, lang) for p in members])

    def launch_pages(self) -> None:
        d = self.d
        for name in d.content.keys("page"):
            en = d.content.page(name, "en")
            if name in ("home", "plugins", "guides") or not en or not en.get("path") or is_guide_article(en):
                continue
            for lang in d.langs:
                doc, noindex = self.page_text(name, lang)
                if not doc:
                    continue  # unapproved drafts are never published
                h1 = doc.get("h1") or doc["title"]
                date = en.get("date", "") if en.get("guide") else ""  # a dated guide outside /guides/, like /install
                page = {"title": doc["title"], "description": doc["description"], "noindex": noindex,
                        "lastmod": date or None,
                        "alternates": {} if noindex else self.alternates("page", name, en["path"]),
                        "jsonld": self.jsonld([], doc.get("faq"), [article_ld(h1, lang, date)] if date else None)}
                self.write("page.html", en["path"], lang, page, doc=doc, h1=h1,
                           body_html=md(doc.get("body_md"), lang), date=fmt_date(date, lang))

    def picks(self, html: str, lang: str) -> tuple[str, list[dict]]:
        """Swap each [[plugins: owner/name, ...]] paragraph for plugin cards; return the html and every card shown.
        Ids that aren't listed (held back, hidden, renamed away) are skipped, so the text never links to nothing."""
        live = {p.id: p for p in self.d.plugins}
        shown: list[dict] = []

        def cards(m: re.Match) -> str:
            ids = [i.strip() for i in m.group(1).split(",") if i.strip()]
            views = [self.view(live[i], lang) for i in ids if i in live]
            shown.extend(views)
            if not views:
                return ""
            return self.env.get_template("partials/pick_list.html").render(views=views, **self.common(lang))

        return PICKS_RE.sub(cards, html), shown

    def guide_crumbs(self, lang: str) -> list[tuple[str, str]]:
        t = strings(lang)
        crumbs = [(t["breadcrumb_home"], SITE + lang_path(lang, "/"))]
        if self.guides_path:
            crumbs.append((t["nav_guides"], SITE + lang_path(lang, self.guides_path)))
        return crumbs

    def guide_pages(self) -> None:
        """Articles under /guides/: approved text with plugin cards placed by [[plugins: ...]] markers."""
        for name, en in self.guides:
            if not is_guide_article(en):
                continue
            path = en["path"]
            for lang in self.d.langs:
                doc, noindex = self.page_text(name, lang)
                intro_html, intro_cards = self.picks(md(doc.get("intro_md"), lang), lang)
                body_html, body_cards = self.picks(md(doc.get("body_md"), lang), lang)
                seen: dict[str, dict] = {}
                for v in intro_cards + body_cards:
                    seen.setdefault(v["id"], v)
                h1 = doc.get("h1") or doc["title"]
                extra = [article_ld(h1, lang, en["date"])]
                if seen:
                    extra.append({"@type": "ItemList", "itemListElement": [
                        {"@type": "ListItem", "position": n + 1, "name": v["name"], "url": SITE + v["url"]}
                        for n, v in enumerate(seen.values())]})
                page = {"title": doc["title"], "description": doc["description"], "noindex": noindex,
                        "lastmod": en["date"], "alternates": {} if noindex else self.alternates("page", name, path),
                        "jsonld": self.jsonld(self.guide_crumbs(lang) + [(h1, SITE + lang_path(lang, path))],
                                              doc.get("faq"), extra)}
                self.write("guide.html", path, lang, page, doc=doc, h1=h1, intro_html=intro_html, body_html=body_html,
                           date=fmt_date(en["date"], lang), tiles=self.tiles(lang))

    def guides_hub(self) -> None:
        """/guides: every published guide, newest first, under the hub's own approved text."""
        path = self.guides_path
        if not path:
            return
        # The hub changes when a guide does, or when its own text does (an optional "date" on the hub's English doc).
        hub_en = self.d.content.page("guides", "en") or {}
        modified = max([en.get("date", "") for _, en in self.guides] + [hub_en.get("date", "")])
        for lang in self.d.langs:
            doc, noindex = self.page_text("guides", lang)
            h1 = doc.get("h1") or doc["title"]
            items = []
            for name, en in self.guides:
                g, _ = self.page_text(name, lang)
                items.append({"title": g.get("h1") or g["title"], "description": g["description"], "kind": en.get("kind"),
                              "url": lang_path(lang, en["path"]), "date": fmt_date(en.get("date", ""), lang)})
            items.sort(key=lambda it: GUIDE_KINDS.index(it["kind"]) if it["kind"] in GUIDE_KINDS else len(GUIDE_KINDS))
            groups = [(k, [it for it in items if it["kind"] == k]) for k in GUIDE_KINDS]
            groups = [(k, its) for k, its in groups if its]
            extra = []
            if modified:
                extra.append({"@type": "CollectionPage", "name": h1, "url": SITE + lang_path(lang, path),
                              "inLanguage": HREFLANG[lang], "dateModified": modified})
            if items:
                extra.append({"@type": "ItemList", "itemListElement": [
                    {"@type": "ListItem", "position": n + 1, "name": it["title"], "url": SITE + it["url"]}
                    for n, it in enumerate(items)]})
            page = {"title": doc["title"], "description": doc["description"], "noindex": noindex,
                    "lastmod": modified or None,
                    "alternates": {} if noindex else self.alternates("page", "guides", path),
                    "jsonld": self.jsonld(self.guide_crumbs(lang), None, extra)}
            self.write("guides.html", path, lang, page, doc=doc, h1=h1,
                       body_html=md(doc.get("body_md"), lang), groups=groups, date=fmt_date(modified, lang))

    def not_found(self) -> None:
        t = strings("en")
        self.write("404.html", "/404", "en", {"title": t["not_found_title"], "description": t["not_found_text"],
                                               "noindex": True})

    def sitemaps(self) -> None:
        out = self.out
        index = ['<?xml version="1.0" encoding="UTF-8"?>',
                 '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for lang in self.d.langs:
            lines = ['<?xml version="1.0" encoding="UTF-8"?>',
                     '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
            for u in self.result.indexable[lang]:
                alts = "".join(f'<xhtml:link rel="alternate" hreflang="{code}" href="{escape(h)}"/>'
                               for code, h in self.alts.get(u, {}).items())
                lines.append(f"<url><loc>{escape(u)}</loc><lastmod>{self.lastmod[u]}</lastmod>{alts}</url>")
            lines.append("</urlset>")
            (out / f"sitemap-{lang}.xml").write_text("\n".join(lines) + "\n")
            index.append(f"<sitemap><loc>{SITE}/sitemap-{lang}.xml</loc></sitemap>")
        index.append("</sitemapindex>")
        (out / "sitemap.xml").write_text("\n".join(index) + "\n")
        (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /download/\n\n"
                                        f"Sitemap: {SITE}/sitemap.xml\n")

    def llms(self) -> None:
        lines = ["# koplugins", "", "> " + strings("en")["home_description_fallback"], "", "## Pages", ""]
        lines += [f"- {u}" for u in self.result.indexable.get("en", [])]
        lines += ["", "## Data", "", f"- [Plugin catalog (JSON)]({SITE}/api/v1/catalog.json): every listed plugin, free to use"]
        (self.out / "llms.txt").write_text("\n".join(lines) + "\n")

    def data_files(self) -> None:
        d = self.d
        api = self.out / "api" / "v1"
        api.mkdir(parents=True)
        cat = public_catalog(d.plugins, d.builds, d.ratings, d.downloads, d.rules, d.content, d.now)
        (api / "catalog.json").write_text(json.dumps(cat, ensure_ascii=False, separators=(",", ":")))
        (api / "known.json").write_text(json.dumps(public_known(d.known), ensure_ascii=False, separators=(",", ":")))

    def static_files(self) -> None:
        src = HERE / "static"
        if src.exists():
            shutil.copytree(src, self.out / "static")


def load_data(settings: Settings, now: datetime, include_drafts: bool) -> Data:
    if not (settings.data_dir / "catalog.json").exists():
        raise FileNotFoundError("data/catalog.json is missing; run `kop crawl` first")
    rules = HostingRules.load(settings.data_dir / "hosting.json")
    deny_path = settings.data_dir / "denylist.json"
    denied = {r.lower() for r in (json.loads(deny_path.read_text()) if deny_path.exists() else {}).get("repos", [])}
    catalog = [p for p in read_catalog(settings.data_dir / "catalog.json") if p.details.full_name.lower() not in denied]
    content = load_content(settings.content_dir)
    db = DB(settings.db_path)
    return Data(
        settings=settings, now=now,
        plugins=[p for p in catalog if p.level == "listed" and rules.mode(p) != "hidden"],
        known=[p for p in catalog if p.level == "known"],
        rules=rules, content=content, langs=enabled_langs(content, include_drafts),
        ratings=db.ratings(), downloads=db.download_totals(), weekly=db.weekly_downloads(now.date()),
        builds=db.all_builds(), old_ids=IdRegistry(settings.data_dir / "ids.json").old_ids(),
        include_drafts=include_drafts,
    )


def build_site(settings: Settings, out: Path, now: datetime, *, include_drafts: bool = False) -> BuildResult:
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    b = Builder(load_data(settings, now, include_drafts), out)
    b.plugin_pages()
    b.redirects()
    b.home_pages()
    b.browse_pages()
    b.category_pages()
    b.launch_pages()
    b.guide_pages()
    b.guides_hub()
    b.not_found()
    b.sitemaps()
    b.llms()
    b.data_files()
    b.static_files()
    if settings.indexnow_key:
        (out / f"{settings.indexnow_key}.txt").write_text(settings.indexnow_key)
    (out / "indexable.json").write_text(json.dumps(b.result.indexable, indent=1) + "\n")
    (out / "build.json").write_text(json.dumps({"plugin_pages": len(b.d.plugins)}) + "\n")
    return b.result
