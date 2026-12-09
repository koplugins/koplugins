"""Find KOReader plugins on GitHub and fetch what the catalog, packager and pages need."""

from __future__ import annotations

import base64
import math
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Callable

import httpx

from kop.models import Release, RepoDetails

API = "https://api.github.com"
SEARCH_CAP = 1000  # GitHub search returns at most 1000 results per query
EPOCH = date(2008, 1, 1)
DETAILS_BATCH = 40  # 100 repos with tree + release per query makes GitHub return 502
MAX_DOWNLOAD = 300 * 1024 * 1024

TOPIC_QUERY = "topic:koreader-plugin"
NAME_QUERY = "koplugin in:name"

NODES_QUERY = """
query($ids: [ID!]!) {
  nodes(ids: $ids) {
    ... on Repository {
      id name owner { login } url description stargazerCount pushedAt createdAt isFork isArchived
      licenseInfo { spdxId }
      repositoryTopics(first: 20) { nodes { topic { name } } }
      defaultBranchRef { name target { ... on Commit { oid committedDate } } }
      latestRelease { tagName publishedAt releaseAssets(first: 20) { nodes { name downloadUrl } } }
      object(expression: "HEAD:") { ... on Tree { entries { name type } } }
    }
  }
}
"""


class GitHubError(Exception):
    pass


@dataclass
class ReleaseNote:
    tag: str
    published_at: str
    body_md: str


class GitHubClient:
    def __init__(
        self,
        token: str,
        http: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        min_interval: float = 2.1,
        today: date | None = None,
        retries: int = 3,
    ):
        self.http = http or httpx.Client(base_url=API, timeout=30)
        self.headers = {"Accept": "application/vnd.github+json", "User-Agent": "koplugins-crawler"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        self.sleep = sleep
        self.min_interval = min_interval  # search API allows 30 requests/minute
        self.today = today or datetime.now(timezone.utc).date()
        self.retries = max(1, retries)

    # -- HTTP -------------------------------------------------------------

    def _send(self, method: str, url: str, headers: dict | None = None, **kw) -> httpx.Response:
        last = ""
        for attempt in range(self.retries):
            try:
                r = self.http.request(method, url, headers={**self.headers, **(headers or {})}, **kw)
            except httpx.TransportError as e:
                last = f"{type(e).__name__}: {e}"
            else:
                if r.status_code < 300 or r.status_code == 404:
                    return r
                last = f"HTTP {r.status_code}: {r.text[:200]}"
                if r.status_code < 500 and r.status_code not in (403, 429):
                    break
            if attempt < self.retries - 1:
                self.sleep(5 * 2**attempt)
        raise GitHubError(f"{method} {url} failed: {last}")

    def _request(self, method: str, url: str, **kw) -> dict:
        r = self._send(method, url, **kw)
        if r.status_code == 404:
            raise GitHubError(f"{method} {url} failed: HTTP 404")
        return r.json()

    def _search_page(self, q: str, page: int) -> dict:
        if self.min_interval:
            self.sleep(self.min_interval)
        return self._request("GET", "/search/repositories", params={"q": q, "per_page": 100, "page": page})

    # -- search -----------------------------------------------------------

    def search(self, query: str) -> list[str]:
        first = self._search_page(query, 1)
        if first.get("total_count", 0) <= SEARCH_CAP:
            ids = self._collect(query, first)
        else:
            mid = EPOCH + (self.today - EPOCH) // 2
            ids = self._search_split(query, EPOCH, mid) + self._search_split(query, mid + timedelta(days=1), self.today)
        return list(dict.fromkeys(ids))

    def _search_split(self, query: str, start: date, end: date) -> list[str]:
        q = f"{query} created:{start.isoformat()}..{end.isoformat()}"
        first = self._search_page(q, 1)
        if first.get("total_count", 0) > SEARCH_CAP and start < end:
            mid = start + (end - start) // 2
            return self._search_split(query, start, mid) + self._search_split(query, mid + timedelta(days=1), end)
        return self._collect(q, first)

    def _collect(self, q: str, first: dict) -> list[str]:
        ids = [i["node_id"] for i in first.get("items", [])]
        pages = min(SEARCH_CAP // 100, math.ceil(first.get("total_count", 0) / 100))
        for page in range(2, pages + 1):
            items = self._search_page(q, page).get("items", [])
            if not items:
                break
            ids += [i["node_id"] for i in items]
        return ids

    # -- details ----------------------------------------------------------

    def details(self, node_ids: list[str]) -> list[RepoDetails]:
        out: list[RepoDetails] = []
        for i in range(0, len(node_ids), DETAILS_BATCH):
            body = self._request(
                "POST", "/graphql",
                json={"query": NODES_QUERY, "variables": {"ids": node_ids[i : i + DETAILS_BATCH]}},
            )
            errors = body.get("errors") or []
            # Deleted or private repos come back as null nodes with NOT_FOUND errors; skip just those.
            if errors and (not (body.get("data") or {}).get("nodes") or any(e.get("type") != "NOT_FOUND" for e in errors)):
                raise GitHubError(f"GraphQL errors: {errors[:2]}")
            out += [_parse(n) for n in body["data"]["nodes"] if n]
        return out

    def discover(self) -> list[RepoDetails]:
        sources: dict[str, list[str]] = {}
        for label, query in (("topic", TOPIC_QUERY), ("name", NAME_QUERY)):
            for node_id in self.search(query):
                sources.setdefault(node_id, []).append(label)
        repos = self.details(list(sources))
        for r in repos:
            r.discovered_by = sources.get(r.node_id, [])
        return repos

    # -- files ------------------------------------------------------------

    def readme(self, owner: str, name: str) -> str | None:
        r = self._send("GET", f"/repos/{owner}/{name}/readme", headers={"Accept": "application/vnd.github.raw"})
        return None if r.status_code == 404 else r.text

    def releases(self, owner: str, name: str, n: int = 10) -> list[ReleaseNote]:
        r = self._send("GET", f"/repos/{owner}/{name}/releases", params={"per_page": n})
        if r.status_code == 404:
            return []
        return [ReleaseNote(x.get("tag_name") or "", x.get("published_at") or "", x.get("body") or "") for x in r.json()]

    def license_file(self, owner: str, name: str) -> tuple[str, bytes] | None:
        r = self._send("GET", f"/repos/{owner}/{name}/license")
        if r.status_code == 404:
            return None
        body = r.json()
        return body.get("name") or "LICENSE", base64.b64decode(body.get("content") or "")

    def download(self, url: str, max_bytes: int = MAX_DOWNLOAD, timeout: float = 60.0) -> bytes:
        try:
            with self.http.stream("GET", url, headers=self.headers, follow_redirects=True, timeout=timeout) as r:
                if r.status_code >= 300:
                    raise GitHubError(f"GET {url} failed: HTTP {r.status_code}")
                chunks, size = [], 0
                for chunk in r.iter_bytes():
                    size += len(chunk)
                    if size > max_bytes:
                        raise GitHubError(f"GET {url}: larger than {max_bytes} bytes")
                    chunks.append(chunk)
                return b"".join(chunks)
        except httpx.HTTPError as e:
            raise GitHubError(f"GET {url} failed: {type(e).__name__}: {e}") from e


def _parse(n: dict) -> RepoDetails:
    entries = (n.get("object") or {}).get("entries") or []
    rel = n.get("latestRelease")
    release = None
    if rel:
        assets = (rel.get("releaseAssets") or {}).get("nodes") or []
        zips = [a for a in assets if a["name"].lower().endswith(".zip")]
        zips.sort(key=lambda a: ".koplugin" not in a["name"].lower())
        release = Release(tag=rel.get("tagName") or "", published_at=rel.get("publishedAt") or "",
                          zip_assets=[a["downloadUrl"] for a in zips])
    branch = n.get("defaultBranchRef") or {}
    target = branch.get("target") or {}
    return RepoDetails(
        node_id=n["id"],
        owner=n["owner"]["login"],
        name=n["name"],
        url=n["url"],
        description=n.get("description"),
        stars=n.get("stargazerCount", 0),
        pushed_at=n.get("pushedAt") or "",
        created_at=n.get("createdAt") or "",
        is_fork=bool(n.get("isFork")),
        is_archived=bool(n.get("isArchived")),
        has_readme=any(e["type"] == "blob" and e["name"].lower().startswith("readme") for e in entries),
        plugin_dirs=sorted(e["name"] for e in entries if e["type"] == "tree" and e["name"].lower().endswith(".koplugin")),
        has_meta_lua=any(e["type"] == "blob" and e["name"] == "_meta.lua" for e in entries),
        default_branch=branch.get("name") or "main",
        license=(n.get("licenseInfo") or {}).get("spdxId"),
        topics=[t["topic"]["name"] for t in (n.get("repositoryTopics") or {}).get("nodes", [])],
        latest_release=release,
        head_oid=target.get("oid") or "",
        head_date=target.get("committedDate") or n.get("pushedAt") or "",
    )
