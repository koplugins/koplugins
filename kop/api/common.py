"""Helpers shared by the API routes."""

from __future__ import annotations

import hashlib
import re
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

BOT_RE = re.compile(r"bot|crawler|spider|slurp|facebookexternalhit|preview", re.I)
LINK_RE = re.compile(r"https?://|www\.|\b[a-z0-9-]+\.(com|net|org|io|ru|cn|xyz|info|top|me|app|dev|site|online|shop|biz)\b", re.I)


def client_ip(request: Request) -> str:
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "")


def ip_hash(salt: str, day: str, ip: str) -> str:
    return hashlib.sha256(f"{salt}|{day}|{ip}".encode()).hexdigest()[:32]


def is_bot(user_agent: str | None) -> bool:
    return not user_agent or bool(BOT_RE.search(user_agent))


def require_origin(request: Request) -> None:
    if request.headers.get("origin") != request.app.state.settings.site_origin:
        raise HTTPException(status_code=403, detail="bad origin")


class RateLimiter:
    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)

    def allow(self, key: str, limit: int, window: int) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and q[0] <= now - window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


class Moved(Exception):
    """The plugin id in this URL is an old id; answered with a 301 to the same URL under the new id."""

    def __init__(self, url: str):
        self.url = url


def raise_if_moved(request: Request, pid: str) -> None:
    new = request.app.state.live.old_ids().get(pid)
    if new:
        path = request.url.path
        i = path.index(pid)
        url = path[:i] + new + path[i + len(pid):]
        raise Moved(url + (f"?{request.url.query}" if request.url.query else ""))
