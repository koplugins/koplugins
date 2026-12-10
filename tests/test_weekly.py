import pytest

from kop.content import load_content
from kop.factsheet import render_factsheet
from kop.hosting import HostingRules
from kop.weekly import draft_notices, next_queue
from tests.content_helpers import EN_DOC, write_doc
from tests.helpers import make_plugin


@pytest.fixture
def content_factory(tmp_path):
    def make(approved_ids=(), readme_shas=None):
        root = tmp_path / "content"
        for pid in approved_ids:
            write_doc(root, "plugin", pid, "en", EN_DOC | {"id": pid, "approved": True, "readme_sha": (readme_shas or {}).get(pid, "")})
        return load_content(root)
    return make


def test_queue_featured_first_and_skips_approved(content_factory):
    plugins = [make_plugin(node_id="A", name="a", stars=5), make_plugin(node_id="B", name="b", stars=40),
               make_plugin(node_id="C", name="c", stars=12)]
    c = content_factory(approved_ids=["alice/c"])
    assert next_queue(plugins, c, {}, 25) == ["alice/b", "alice/a"]


def test_queue_adds_changed_readmes_after_new_ones(content_factory):
    plugins = [make_plugin(node_id="A", name="a", stars=5), make_plugin(node_id="C", name="c", stars=12)]
    c = content_factory(approved_ids=["alice/c"], readme_shas={"alice/c": "old"})
    assert next_queue(plugins, c, {"alice/c": "new"}, 25) == ["alice/a", "alice/c"]
    assert next_queue(plugins, c, {"alice/c": "old"}, 25) == ["alice/a"]
    assert next_queue(plugins, c, {}, 1) == ["alice/a"]


def test_notices_only_unlicensed_unsent_not_opted_out(tmp_path):
    rules = HostingRules.load(tmp_path / "h.json")
    rules.opt_out("alice/c")
    plugins = [make_plugin(node_id="A", name="a", license=None), make_plugin(node_id="B", name="b", license="MIT"),
               make_plugin(node_id="C", name="c", license=None), make_plugin(node_id="D", name="d", license=None)]
    drafts = draft_notices(plugins, rules, {"alice/d"}, 25)
    assert list(drafts) == ["alice/a"] and "https://koplugins.com/plugin/alice/a" in drafts["alice/a"]
    assert "support@koplugins.com" in drafts["alice/a"] and "license" in drafts["alice/a"].lower()


def test_factsheet_lists_claims_with_sources():
    sheet = render_factsheet(EN_DOC | {"approved": False})
    assert "PAGE /plugin/alice/simpleui" in sheet and "Adds a home screen — source: README line 1" in sheet
    assert "Approved: no" in sheet
