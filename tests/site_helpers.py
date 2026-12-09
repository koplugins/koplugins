import json
from dataclasses import replace

from kop.content import source_sha
from kop.db import DB
from kop.hosting import HostingRules
from kop.packaging import Package
from kop.site.build import build_site
from tests.content_helpers import EN_DOC, JA_DOC, page_doc, write_doc
from tests.helpers import NOW, make_plugin, seed_catalog


class Output:
    def __init__(self, out, result):
        self.out, self.result = out, result

    def read(self, rel):
        return (self.out / rel).read_text()

    def exists(self, rel):
        return (self.out / rel).exists()


class Site:
    def __init__(self, settings, tmp_path):
        self.settings, self.tmp = settings, tmp_path
        self.plugins = [make_plugin()]
        seed_catalog(settings, self.plugins)
        self.n = 0
        for name in ("home", "install", "about"):
            write_doc(settings.content_dir, "page", name, "en", page_doc(name))

    def _content(self, kind, key, lang, doc):
        write_doc(self.settings.content_dir, kind, key, lang, doc)
        return self

    def with_en_doc(self, approved=True, pid="alice/simpleui", **extra):
        return self._content("plugin", pid, "en", EN_DOC | {"id": pid, "approved": approved} | extra)

    def with_ja_doc(self, current=True, pid="alice/simpleui"):
        sha = source_sha(EN_DOC | {"id": pid}) if current else "stale"
        return self._content("plugin", pid, "ja", JA_DOC | {"id": pid, "source_sha": sha})

    def enable(self, lang):
        for name in ("home", "install", "about"):
            write_doc(self.settings.content_dir, "page", name, lang,
                      page_doc(name, lang, checked=True, source_sha=source_sha(page_doc(name))))
        return self

    def with_old_id(self, old, new):
        (self.settings.data_dir / "ids.json").write_text(json.dumps({"R_1": {"id": new, "base": new, "old": [old]}}))
        return self

    def hide(self, pid):
        rules = HostingRules.load(self.settings.data_dir / "hosting.json")
        rules.hide(pid)
        rules.save()
        return self

    def seed_build(self, pid, version, folder="simpleui.koplugin"):
        DB(self.settings.db_path).add_build(pid, version, Package(f"{folder}-{version}.zip", folder, b"z", "c" * 64, 1),
                                            "2026-12-09T00:00:00+00:00")
        return self

    def unmaintained(self, pid):
        self.plugins = [replace(p, maintained=False) if p.id == pid else p for p in self.plugins]
        seed_catalog(self.settings, self.plugins)
        return self

    def with_plugins(self, n, **overrides):
        self.plugins = [make_plugin(node_id=f"P{i}", owner=f"owner{i}", name=f"plugin-number-{i}.koplugin",
                                    stars=50 - i, **overrides) for i in range(n)]
        seed_catalog(self.settings, self.plugins)
        return self

    def add_plugin(self, **overrides):
        self.plugins.append(make_plugin(**overrides))
        seed_catalog(self.settings, self.plugins)
        return self

    def build(self, include_drafts=False):
        self.n += 1
        out = self.tmp / f"out{self.n}"
        return Output(out, build_site(self.settings, out, NOW, include_drafts=include_drafts))
