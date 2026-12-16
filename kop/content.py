"""Content documents (pages, categories, plugin summaries) in three languages, and the checks they must pass.

Layout: content/pages/<name>/<lang>.json, content/categories/<key>/<lang>.json, content/plugins/<owner>/<name>/<lang>.json
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from kop.categories import CATEGORIES
from kop.i18n import KEY_PAGES, LANGS, TEXT_LIMITS

COPY_RUN = 12  # words in a row shared with the README = copying
TAGLINE_MAX = {"en": 120, "ja": 60, "zh-tw": 50}
FEEDBACK_MAX = 3  # points per plugin
FEEDBACK_TEXT_MAX = {"en": 160, "ja": 80, "zh-tw": 70}
FEEDBACK_DOMAINS = ("github.com", "mobileread.com", "news.ycombinator.com", "reddit.com")
LINK_RE = re.compile(r"https?://|www\.|\b[a-z0-9-]+\.(com|net|org|io|ru|cn|xyz|info|top|me|app|dev|site|online|shop|biz)\b", re.I)
MIN_WORDS = {"plugin": 400, "page": 150, "category": 150}
TEXT_FIELDS = ["title", "description", "h1", "tagline", "summary_md", "install_md", "body_md", "intro_md", "faq"]
BANNED = [
    "drafted with ai",
    "official koreader plugin directory",
    "official plugin directory",
    "official koreader plugin store",
    "open vsx",
    "open-vsx",
    "eclipse",
]
REQUIRED = {
    ("plugin", "en"): ["id", "title", "description", "tagline", "summary_md", "faq", "works_on", "cjk", "category",
                       "facts", "approved"],
    ("plugin", "tr"): ["id", "title", "description", "tagline", "summary_md", "faq", "source_sha"],
    ("page", "en"): ["path", "title", "description", "h1", "body_md", "approved"],
    ("page", "tr"): ["title", "description", "h1", "body_md", "source_sha"],
    ("category", "en"): ["title", "description", "h1", "intro_md", "faq", "approved"],
    ("category", "tr"): ["title", "description", "h1", "intro_md", "faq", "source_sha"],
}
FOLDERS = {"page": "pages", "category": "categories", "plugin": "plugins"}
TOKEN_RE = re.compile(
    r"`[^`]+`"                                   # code spans
    r"|[A-Za-z0-9_.-]+\.koplugin"                # plugin folder names
    r"|[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]*[A-Za-z0-9_-]"  # paths
    r"|v?\d+(?:\.\d+)+"                          # versions
    r"|\d+"                                      # numbers
)


def banned_in(text: str) -> list[str]:
    """Banned phrases in lowercased text; a phrase must start a word ('unofficial' is not 'official')."""
    return [b for b in BANNED if re.search(r"(?<![a-z])" + re.escape(b), text)]


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def source_sha(en_doc: dict) -> str:
    body = {k: en_doc[k] for k in TEXT_FIELDS if k in en_doc}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _text(doc: dict, with_title: bool = False) -> str:
    parts = [doc.get(k) or "" for k in ("summary_md", "install_md", "body_md", "intro_md")]
    parts += [f"{f.get('q', '')} {f.get('a', '')}" for f in doc.get("faq") or []]
    if with_title:
        parts += [doc.get("title") or "", doc.get("description") or "", doc.get("h1") or "", doc.get("tagline") or ""]
    return "\n".join(p for p in parts if p)


def _copied_run(text: str, readme: str) -> str | None:
    rw = words(readme)
    runs = {" ".join(rw[i : i + COPY_RUN]) for i in range(len(rw) - COPY_RUN + 1)}
    tw = words(text)
    for i in range(len(tw) - COPY_RUN + 1):
        run = " ".join(tw[i : i + COPY_RUN])
        if run in runs:
            return run
    return None


@dataclass
class Content:
    docs: dict[tuple[str, str, str], dict] = field(default_factory=dict)  # (kind, key, lang) -> doc
    files: dict[tuple[str, str, str], Path] = field(default_factory=dict)
    taglines: dict[str, dict[str, str]] = field(default_factory=dict)  # lang -> {plugin id: one-line description}
    names: dict[str, str] = field(default_factory=dict)  # plugin id -> display name, e.g. "SimpleUI"
    home: dict = field(default_factory=dict)  # content/home.json, e.g. {"not_on_home": ["omer-faruq/appstore"]}
    # content/feedback/<lang>.json: readers' feedback from public discussions, in our words.
    # en: {plugin id: [{"text", "url", "where", "date"}]}; ja/zh-tw: {plugin id: [text, ...]} in the English order.
    feedback: dict[str, dict] = field(default_factory=dict)

    @property
    def not_on_home(self) -> set[str]:
        """Plugins that keep their page and listing but never appear on the home page."""
        ids = self.home.get("not_on_home", [])
        return set(ids) if isinstance(ids, list) else set()

    def get(self, kind: str, key: str, lang: str) -> dict | None:
        return self.docs.get((kind, key, lang))

    def page(self, name: str, lang: str) -> dict | None:
        return self.get("page", name, lang)

    def category(self, key: str, lang: str) -> dict | None:
        return self.get("category", key, lang)

    def plugin(self, plugin_id: str, lang: str) -> dict | None:
        return self.get("plugin", plugin_id, lang)

    def keys(self, kind: str) -> list[str]:
        return sorted({k for (kd, k, _) in self.docs if kd == kind})

    def paths(self) -> list[Path]:
        return sorted(self.files.values())


def parse_path(content_dir: Path, path: Path) -> tuple[str, str, str] | None:
    rel = path.relative_to(content_dir).parts
    kind = {v: k for k, v in FOLDERS.items()}.get(rel[0])
    if kind is None or path.suffix != ".json" or path.stem not in LANGS:
        return None
    return kind, "/".join(rel[1:-1]), path.stem


def load_content(content_dir: str | Path) -> Content:
    content_dir = Path(content_dir)
    c = Content()
    for path in sorted(content_dir.rglob("*.json")) if content_dir.exists() else []:
        key = parse_path(content_dir, path)
        if key:
            c.docs[key] = json.loads(path.read_text())
            c.files[key] = path
    names = content_dir / "names.json"
    if names.exists():
        c.names = json.loads(names.read_text() or "{}")
    home = content_dir / "home.json"
    if home.exists():
        c.home = json.loads(home.read_text() or "{}")
    for lang in LANGS:
        p = content_dir / "feedback" / f"{lang}.json"
        if p.exists():
            c.feedback[lang] = json.loads(p.read_text() or "{}")
    for lang in LANGS:
        p = content_dir / "taglines" / f"{lang}.json"
        if p.exists():
            c.taglines[lang] = json.loads(p.read_text() or "{}")
    return c


def is_latin(text: str) -> bool:
    letters = [ch for ch in text or "" if ch.isalpha()]
    return bool(letters) and sum(ch.isascii() for ch in letters) / len(letters) >= 0.8


NAME_MAX = 40


def _text_problems(text, lang: str, denylist: dict) -> list[str]:
    if not isinstance(text, str) or not text.strip():
        return ["empty"]
    errs = []
    if lang != "en" and is_latin(text):
        errs.append("not translated")  # English left in a ja/zh-tw file would show English on that page
    if len(text) > FEEDBACK_TEXT_MAX[lang]:
        errs.append(f"{len(text)} characters; at most {FEEDBACK_TEXT_MAX[lang]}")
    if LINK_RE.search(text):
        errs.append("contains a link")
    if "<" in text or ">" in text:
        errs.append("contains < or >")
    errs += [f"banned text: '{b}'" for b in banned_in(text.lower())]
    errs += [f"names a denied site {d}" for d in denylist.get("domains", []) if d.lower() in text.lower()]
    return errs


def _source_problems(point: dict, denylist: dict) -> list[str]:
    url = point.get("url") or ""
    errs = []
    m = re.match(r"https://([^/?#]+)", url)
    if not m:
        errs.append("source must be https")
    host = (m.group(1) if m else re.sub(r"^[a-z]+://", "", url).split("/")[0]).lower()
    if not any(host == d or host.endswith("." + d) for d in FEEDBACK_DOMAINS):
        errs.append("source not on an allowed site")
    errs += ["source names a denied site" for d in denylist.get("domains", []) if d.lower() in url.lower()]
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", point.get("date") or ""):
        errs.append("date must be YYYY-MM")
    if not (point.get("where") or "").strip():
        errs.append("where is empty")
    return errs


def validate_feedback(feedback: dict[str, dict], denylist: dict) -> list[str]:
    """Readers' feedback points: at most FEEDBACK_MAX per plugin, each with an allowed https source."""
    errs = []
    en = feedback.get("en", {})
    for pid, points in en.items():
        where = f"feedback/en.json: {pid}"
        if not isinstance(points, list):
            errs.append(f"{where}: must be a list")
            continue
        if len(points) > FEEDBACK_MAX:
            errs.append(f"{where}: {len(points)} points; at most {FEEDBACK_MAX}")
        for point in points:
            if not isinstance(point, dict):
                errs.append(f"{where}: each point needs text, url, where and date")
                continue
            errs += [f"{where}: {e}" for e in _text_problems(point.get("text"), "en", denylist) + _source_problems(point, denylist)]
    for lang, mapping in sorted(feedback.items()):
        if lang == "en":
            continue
        for pid, texts in mapping.items():
            where = f"feedback/{lang}.json: {pid}"
            want = len(en.get(pid) or [])
            if not isinstance(texts, list) or len(texts) != want:
                errs.append(f"{where}: {len(texts) if isinstance(texts, list) else 0} points; English has {want}")
                continue
            for text in texts:
                errs += [f"{where}: {e}" for e in _text_problems(text, lang, denylist)]
    return errs


def validate_names(mapping: dict) -> list[str]:
    errs = []
    for pid, name in mapping.items():
        if not isinstance(name, str) or not name.strip() or len(name) > NAME_MAX:
            errs.append(f"{pid}: display name must be 1-{NAME_MAX} characters")
        elif LINK_RE.search(name) or "<" in name or ">" in name:
            errs.append(f"{pid}: display name contains a link or < >")
    return errs


def validate_taglines(mapping: dict, lang: str, denylist: dict) -> list[str]:
    errs = []
    for pid, line in mapping.items():
        if line == "":
            continue  # an explicit "no line"
        if not isinstance(line, str) or not line.strip():
            errs.append(f"{pid}: empty")
            continue
        if len(line) > TAGLINE_MAX[lang]:
            errs.append(f"{pid}: {len(line)} characters; at most {TAGLINE_MAX[lang]}")
        if LINK_RE.search(line):
            errs.append(f"{pid}: contains a link")
        if "<" in line or ">" in line:
            errs.append(f"{pid}: contains < or >")
        errs += [f"{pid}: banned text '{b}'" for b in banned_in(line.lower())]
        errs += [f"{pid}: names a denied site {d}" for d in denylist.get("domains", []) if d.lower() in line.lower()]
    return errs


def validate(doc: dict, kind: str, lang: str, readme_text: str | None, denylist: dict) -> list[str]:
    errs = [f"missing field: {f}" for f in REQUIRED[(kind, "en" if lang == "en" else "tr")] if f not in doc]
    if errs:
        return errs
    if lang == "en" and not isinstance(doc["approved"], bool):
        errs.append("approved must be true or false")
    if "checked" in doc and not isinstance(doc["checked"], bool):
        errs.append("checked must be true or false")

    for fld in ("title", "description"):
        lo, hi = TEXT_LIMITS[lang][fld]
        n = len(doc[fld])
        if not lo <= n <= hi:
            errs.append(f"{fld} is {n} characters; needs {lo}-{hi}")

    text = _text(doc)
    if lang == "en":
        n = len(words(text))
        if n < MIN_WORDS[kind]:
            errs.append(f"only {n} words; needs at least {MIN_WORDS[kind]}")

    everything = _text(doc, with_title=True).lower()
    if "{{" in everything and (lang != "en" or doc.get("approved") is True):
        errs.append("placeholder left in the text (like {{HANDLE}}); fill it in before approving")
    errs += [f"banned text: '{b}'" for b in banned_in(everything)]
    errs += [f"links to a denied site: {d}" for d in denylist.get("domains", []) if d.lower() in everything]

    if readme_text and kind == "plugin" and lang == "en":
        run = _copied_run(text, readme_text)
        if run:
            errs.append(f"copies the README: '{run}'")

    if lang == "en":
        facts = doc.get("facts") or []
        if kind == "plugin" and not facts:
            errs.append("no facts listed for review")
        errs += [f"fact without a source: '{f.get('claim', '')}'" for f in facts if not f.get("claim") or not f.get("source")]
        if kind == "plugin" and doc["category"] not in CATEGORIES:
            errs.append(f"unknown category: {doc['category']}")
        if kind == "page" and doc.get("guide") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(doc.get("date", ""))):
            errs.append("a guide needs a date like 2026-12-17 (shown on the page and in the guides list)")
        if kind == "page" and doc.get("guide") and doc.get("kind") not in ("picks", "howto"):
            errs.append('a guide needs a kind: "picks" or "howto" (its group on the guides page)')
    return errs


def _tokens(doc: dict) -> Counter:
    return Counter(TOKEN_RE.findall(_text(doc)))


def consistency(en_doc: dict, tr_doc: dict) -> list[str]:
    errs = []
    if "source_sha" in tr_doc and tr_doc["source_sha"] != source_sha(en_doc):
        errs.append("translation is out of date: the English text changed since it was translated")
    en_t, tr_t = _tokens(en_doc), _tokens(tr_doc)
    missing, extra = en_t - tr_t, tr_t - en_t
    if missing:
        errs.append(f"names, paths or numbers missing from the translation: {sorted(missing)}")
    if extra:
        errs.append(f"names, paths or numbers not in the English: {sorted(extra)}")
    return errs


def indexable(content: Content, kind: str, key: str, lang: str, include_drafts: bool = False) -> bool:
    en = content.get(kind, key, "en")
    if en is None:
        return False
    tr = en if lang == "en" else content.get(kind, key, lang)
    if tr is None:
        return False
    if include_drafts:
        return True
    if en.get("approved") is not True:
        return False
    return lang == "en" or tr.get("source_sha") == source_sha(en)


def enabled_langs(content: Content, include_drafts: bool = False) -> list[str]:
    out = ["en"]
    for lang in LANGS[1:]:
        if include_drafts or all((content.page(n, lang) or {}).get("checked") is True for n in KEY_PAGES):
            out.append(lang)
    return out


def check_content(settings, paths: list[Path] | None = None) -> list[str]:
    """Problems in content docs (all, or the given files): field checks plus translation consistency."""
    denylist_path = settings.data_dir / "denylist.json"
    denylist = json.loads(denylist_path.read_text()) if denylist_path.exists() else {}
    content = load_content(settings.content_dir)
    wanted = {Path(p).resolve() for p in paths} if paths else None
    problems = []
    for (kind, key, lang), doc in sorted(content.docs.items()):
        path = content.files[(kind, key, lang)]
        if wanted is not None and path.resolve() not in wanted:
            continue
        rel = path.relative_to(settings.content_dir)
        errs = validate(doc, kind, lang, None, denylist)
        if lang != "en":
            en = content.get(kind, key, "en")
            errs += ["no English original"] if en is None else consistency(en, doc)
        problems += [f"{rel}: {e}" for e in errs]
    if wanted is None:
        problems += [f"names.json: {e}" for e in validate_names(content.names)]
        off = content.home.get("not_on_home", [])
        if not isinstance(off, list) or not all(isinstance(i, str) and i.count("/") == 1 for i in off):
            problems.append('home.json: not_on_home must be a list of plugin ids like "owner/name"')
        for lang, mapping in sorted(content.taglines.items()):
            problems += [f"taglines/{lang}.json: {e}" for e in validate_taglines(mapping, lang, denylist)]
        problems += validate_feedback(content.feedback, denylist)
    return problems
