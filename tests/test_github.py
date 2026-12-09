import base64
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from kop.github import API, GitHubClient, GitHubError, ReleaseNote

FIX = Path(__file__).parent / "fixtures"
NODES = json.loads((FIX / "graphql_nodes.json").read_text())
TOPIC = json.loads((FIX / "search_topic_p1.json").read_text())
NAME = {"total_count": 2, "incomplete_results": False, "items": [{"node_id": "R_1"}, {"node_id": "R_2"}]}


def _graphql(request):
    ids = json.loads(request.content)["variables"]["ids"]
    return httpx.Response(200, json={"data": {"nodes": [NODES.get(i) for i in ids]}})


def _fixture_handler(request):
    if request.url.path == "/graphql":
        return _graphql(request)
    q = parse_qs(urlparse(str(request.url)).query)["q"][0]
    return httpx.Response(200, json=TOPIC if q.startswith("topic:") else NAME)


def make_client(handler):
    http = httpx.Client(transport=httpx.MockTransport(handler), base_url=API)
    return GitHubClient("t", http=http, sleep=lambda s: None, min_interval=0)


def not_found(request):
    return httpx.Response(404, json={"message": "Not Found"})


@pytest.fixture
def client():
    return make_client(_fixture_handler)


class _Counting:
    """A search client whose fake GitHub says 1500 results until the query is split by date."""

    def __init__(self):
        self.split_queries = 0
        self.client = make_client(self.handle)

    def handle(self, request):
        qs = parse_qs(urlparse(str(request.url)).query)
        q, page = qs["q"][0], int(qs.get("page", ["1"])[0])
        m = re.search(r"created:(\S+)\.\.(\S+)", q)
        if not m:
            return httpx.Response(200, json={"total_count": 1500, "items": []})
        if page == 1:
            self.split_queries += 1
        items = [{"node_id": f"{m.group(1)}-{page}-{i}"} for i in range(100)] if page <= 3 else []
        return httpx.Response(200, json={"total_count": 300, "items": items})


def test_details_parses_markers_readme_release(client):
    [d] = client.details(["R_1"])
    assert d.has_readme is True and d.has_meta_lua is True and d.plugin_dirs == []
    assert d.owner == "doctorhetfield-cmd" and d.name == "simpleui.koplugin" and d.default_branch == "main"


def test_parse_reads_head_commit_and_zip_assets(client):
    [d] = client.details(["R_1"])
    assert d.head_oid == "0123456789abcdef" and d.head_date.startswith("2026-")
    assert d.latest_release.zip_assets[0].endswith("simpleui.koplugin.zip")
    assert len(d.latest_release.zip_assets) == 2


def test_repo_with_two_plugin_dirs_keeps_both(client):
    [d] = client.details(["R_2"])
    assert d.plugin_dirs == ["a.koplugin", "b.koplugin"] and d.latest_release is None


def test_only_zip_assets_kept(client):
    [d] = client.details(["R_3"])
    assert len(d.latest_release.zip_assets) == 1
    assert d.latest_release.zip_assets[0].endswith("weread.koplugin-v1.7.1.zip")


def test_search_splits_when_over_1000():
    c = _Counting()
    ids = c.client.search("koplugin in:name")
    assert c.split_queries >= 2 and len(ids) == len(set(ids)) and len(ids) > 0


def test_discover_merges_sources(client):
    repos = {r.node_id: r for r in client.discover()}
    assert repos["R_1"].discovered_by == ["topic", "name"]
    assert repos["R_3"].discovered_by == ["topic"]
    assert repos["R_2"].discovered_by == ["name"]


def test_http_failure_raises():
    with pytest.raises(GitHubError):
        make_client(lambda request: httpx.Response(500, json={"message": "boom"})).discover()


def test_graphql_errors_raise():
    def handler(request):
        if request.url.path == "/graphql":
            return httpx.Response(200, json={"errors": [{"message": "rate limited"}]})
        return _fixture_handler(request)
    with pytest.raises(GitHubError):
        make_client(handler).details(["R_1"])


def test_details_uses_batches_of_40():
    calls = []

    def handler(request):
        if request.url.path == "/graphql":
            calls.append(len(json.loads(request.content)["variables"]["ids"]))
            return httpx.Response(200, json={"data": {"nodes": []}})
        return _fixture_handler(request)

    make_client(handler).details([f"R_{i}" for i in range(100)])
    assert calls == [40, 40, 20]


def test_license_file_decodes():
    def handler(request):
        assert request.url.path == "/repos/alice/x/license"
        return httpx.Response(200, json={"name": "LICENSE", "content": base64.b64encode(b"MIT License").decode()})
    assert make_client(handler).license_file("alice", "x") == ("LICENSE", b"MIT License")


def test_license_missing_is_none():
    assert make_client(not_found).license_file("alice", "x") is None


def test_readme_raw_and_missing():
    def handler(request):
        assert request.headers["accept"] == "application/vnd.github.raw"
        return httpx.Response(200, text="# Hello")
    assert make_client(handler).readme("alice", "x") == "# Hello"
    assert make_client(not_found).readme("alice", "x") is None


def test_releases_notes():
    def handler(request):
        assert request.url.path == "/repos/alice/x/releases"
        return httpx.Response(200, json=[{"tag_name": "v1.0", "published_at": "2026-11-30T00:00:00Z", "body": "Fixed X"}])
    assert make_client(handler).releases("alice", "x") == [ReleaseNote("v1.0", "2026-11-30T00:00:00Z", "Fixed X")]


def test_download_returns_bytes_and_refuses_oversize():
    c = make_client(lambda request: httpx.Response(200, content=b"x" * 100))
    assert c.download("https://example.test/a.zip") == b"x" * 100
    with pytest.raises(GitHubError):
        c.download("https://example.test/a.zip", max_bytes=10)


def test_not_found_nodes_are_skipped_not_fatal():
    def handler(request):
        return httpx.Response(200, json={"data": {"nodes": [NODES["R_1"], None]},
                                         "errors": [{"type": "NOT_FOUND", "message": "Could not resolve to a node"}]})
    assert [d.node_id for d in make_client(handler).details(["R_1", "R_gone"])] == ["R_1"]


def test_retries_can_be_limited():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(500, json={})
    c = GitHubClient("t", http=httpx.Client(transport=httpx.MockTransport(handler), base_url=API),
                     sleep=lambda s: None, min_interval=0, retries=1)
    with pytest.raises(GitHubError):
        c.readme("a", "b")
    assert len(calls) == 1
