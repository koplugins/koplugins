"""Render the whole site, in every enabled language, into a folder of static files."""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import markdown
from jinja2 import Environment, FileSystemLoader, select_autoescape

from kop.catalog import read_catalog
from kop.config import Settings
from kop.content import Content, enabled_langs, indexable, load_content
from kop.db import DB, Rating
from kop.hosting import HostingRules
from kop.i18n import HREFLANG, HTML_LANG, SITE, prefix, strings
from kop.ids import IdRegistry
from kop.models import Plugin

HERE = Path(__file__).parent
SIMILAR = 5
JS_KEYS = ["readme_loading", "read_on_github", "changes_loading", "changes_none", "reviews_none", "review_write",
           "review_edit", "review_delete", "review_your_rating", "review_placeholder", "review_submit",
           "review_display_name", "review_owner_reply", "review_error", "review_delete_account", "reviews_count",
           "sign_in_google", "sign_out", "no_results", "known_heading", "known_note", "downloads_label"]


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


def md(text: str | None) -> str:
    return markdown.markdown(text or "", extensions=["fenced_code", "tables", "sane_lists"])


def sparkline_svg(weeks: list[int]) -> str:
    if not weeks or not any(weeks):
        return ""
    w, h, top = 120, 28, max(weeks)
    step = w / max(len(weeks) - 1, 1)
    pts = " ".join(f"{i * step:.1f},{h - 2 - (v / top) * (h - 4):.1f}" for i, v in enumerate(weeks))
    return (f'<svg class="spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-hidden="true">'
            f'<polyline fill="none" stroke="currentColor" stroke-width="2" points="{pts}"/></svg>')


def lang_path(lang: str, path: str) -> str:
    """'/' -> '/' or '/ja/'; '/plugin/a/b' -> '/ja/plugin/a/b'."""
    return (prefix(lang) + "/") if path == "/" else prefix(lang) + path


class Builder:
    def __init__(self, data: Data, out: Path):
        self.d, self.out = data, out
        self.env = Environment(loader=FileSystemLoader(HERE / "templates"), autoescape=select_autoescape(["html"]))
        self.result = BuildResult(indexable={lang: [] for lang in data.langs})
        static = HERE / "static"
        files = sorted(static.iterdir()) if static.exists() else []
        self.static_v = hashlib.sha256(b"".join(f.read_bytes() for f in files if f.is_file())).hexdigest()[:10]

    # -- helpers ------------------------------------------------------------

    def common(self, lang: str) -> dict:
        t = strings(lang)
        return {"lang": lang, "html_lang": HTML_LANG[lang], "t": t, "prefix": prefix(lang), "langs": self.d.langs,
                "lang_names": {lg: strings(lg)["lang_name"] for lg in self.d.langs}, "static_v": self.static_v,
                "ga_id": self.d.settings.ga_id, "year": self.d.now.year,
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
        en_doc = d.content.plugin(p.id, "en") or {}
        doc = self.doc_for("plugin", p.id, lang)
        rating = d.ratings.get(p.id)
        det = p.details
        if det.latest_release:
            release_url = f"{det.url}/releases/tag/{det.latest_release.tag}"
        else:
            release_url = f"{det.url}/commit/{det.head_oid}"
        if current:
            provenance = t["provenance"].format(version=served, date=current["built_at"][:10], sha=current["sha256"][:12] + "…")
        else:
            provenance = t["provenance_pending"].format(version=served)
        return {
            "id": p.id, "name": p.name, "url": prefix(lang) + f"/plugin/{p.id}",
            "tagline": (doc or {}).get("tagline") or (en_doc.get("tagline") if lang == "en" else None) or det.description or "",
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
                    "title": (doc or {}).get("title") or t["plugin_title_fallback"].format(name=p.name),
                    "description": (doc or {}).get("description") or t["plugin_description_fallback"].format(name=p.name),
                    "noindex": doc is None,
                    "alternates": self.alternates("plugin", p.id, path) if doc else {},
                    "jsonld": self.jsonld(
                        [(t["breadcrumb_home"], SITE + lang_path(lang, "/")),
                         (v["category_label"], SITE + v["category_url"]), (p.name, SITE + v["url"])],
                        (doc or {}).get("faq")),
                }
                self.write("plugin.html", path, lang, page, p=v, doc=doc,
                           summary_html=md((doc or {}).get("summary_md")), install_html=md((doc or {}).get("install_md")),
                           similar=[self.view(q, lang) for q in similar])

    def redirects(self) -> None:
        live = {p.id for p in self.d.plugins}
        for old, new in self.d.old_ids.items():
            if new not in live or old in live:
                continue
            for lang in self.d.langs:
                target = SITE + prefix(lang) + f"/plugin/{new}"
                self.write("redirect.html", f"/plugin/{old}", lang,
                           {"title": "Moved", "description": "", "noindex": True, "redirect": target, "canonical": target})


def load_data(settings: Settings, now: datetime, include_drafts: bool) -> Data:
    rules = HostingRules.load(settings.data_dir / "hosting.json")
    catalog = read_catalog(settings.data_dir / "catalog.json")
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
    (out / "indexable.json").write_text(json.dumps(b.result.indexable, indent=1) + "\n")
    return b.result
