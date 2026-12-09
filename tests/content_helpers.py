import json
from pathlib import Path

README = ("SimpleUI replaces the KOReader file browser with a home screen that shows your current book, "
          "recent books and a bottom navigation bar so you can move around with one tap.")
README_12_WORDS = "replaces the KOReader file browser with a home screen that shows your current"

_WORDS = ("plugin home screen reading books library shelf tap menu reader device kobo kindle android settings "
          "folder restart update version cover title author progress layout theme bar button page font").split()


def long_text(n: int, seed: int = 0) -> str:
    return " ".join(_WORDS[(i * 7 + seed) % len(_WORDS)] + ("." if i % 15 == 14 else "") for i in range(n))


EN_DOC = {
    "id": "alice/simpleui",
    "title": "SimpleUI KOReader plugin: a home screen for your e-reader",          # 57 chars
    "description": ("SimpleUI gives KOReader a home screen with your current book, recent books and a "
                    "bottom bar. How to install it and what to know first."),
    "tagline": "A home screen and bottom bar for KOReader",
    "summary_md": long_text(380),
    "install_md": "Copy `simpleui.koplugin` to koreader/plugins and restart.",
    "faq": [{"q": "Does it work on Kobo?", "a": "Yes, the README lists Kobo among tested devices."}],
    "works_on": "any",
    "koreader_min": None,
    "cjk": None,
    "category": "interface",
    "facts": [{"claim": "Adds a home screen", "source": "README line 1"}],
    "readme_sha": "",
}

JA_DOC = {
    "id": "alice/simpleui",
    "title": "SimpleUI：KOReader にホーム画面を追加",                       # 22 chars
    "description": "SimpleUI は KOReader に、読書中の本と最近の本、下部のナビゲーションバーを表示するホーム画面を追加します。インストール方法も紹介します。",
    "tagline": "KOReader にホーム画面と下部バーを追加",
    "summary_md": "SimpleUI はホーム画面を追加します。",
    "install_md": "`simpleui.koplugin` を koreader/plugins にコピーして再起動します。",
    "faq": [{"q": "Kobo で使えますか？", "a": "はい。"}],
}


def write_doc(content_dir: Path, kind: str, key: str, lang: str, doc: dict) -> Path:
    folder = {"page": "pages", "category": "categories", "plugin": "plugins"}[kind]
    p = content_dir / folder / key / f"{lang}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
    return p


def page_doc(name: str, lang: str = "en", **extra) -> dict:
    if lang == "en":
        doc = {"path": "/" if name == "home" else f"/{name}", "title": f"{name.title()} page title for KOReader plugins here",
               "description": "x" * 130, "h1": name.title(), "body_md": long_text(200), "faq": [], "approved": True}
    else:
        doc = {"title": "ページタイトルのテストです。十五文字以上", "description": "あ" * 60, "h1": name, "body_md": "本文", "faq": []}
    doc.update(extra)
    return doc
