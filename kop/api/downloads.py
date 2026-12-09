"""GET /download/<owner>/<name>/<version>: count, then redirect to our zip (built on demand) or GitHub's file."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from kop.api.common import client_ip, ip_hash, is_bot, raise_if_moved
from kop.models import Plugin

log = logging.getLogger("kop.downloads")

ON_DEMAND_TIMEOUT = 20.0
FAIL_COOLDOWN = 3600.0  # after a failed build, send GitHub's file for an hour instead of rebuilding
_executor = ThreadPoolExecutor(4, thread_name_prefix="on-demand")

router = APIRouter()


class BuildTracker:
    """On-demand builds for one app: one build per (plugin, version) at a time, and a cooldown after a failure."""

    def __init__(self):
        self.lock = threading.RLock()  # a build that already finished runs its callback inside start()
        self.futures: dict[tuple[str, str], Future] = {}
        self.failed: dict[tuple[str, str], float] = {}

    def _settle(self, key: tuple[str, str], fut: Future) -> None:
        with self.lock:
            if self.futures.get(key) is fut:
                self.futures.pop(key, None)
            if fut.cancelled() or fut.exception() is not None or not fut.result():
                self.failed[key] = time.monotonic()

    def cooling_down(self, key: tuple[str, str]) -> bool:
        with self.lock:
            t = self.failed.get(key)
            return t is not None and time.monotonic() - t < FAIL_COOLDOWN

    def start(self, builder, plugin: Plugin) -> Future:
        key = (plugin.id, plugin.version)
        with self.lock:
            fut = self.futures.get(key)
            if fut is None or fut.done():
                self.failed.pop(key, None)
                fut = _executor.submit(builder, plugin)
                self.futures[key] = fut
                fut.add_done_callback(lambda f, k=key: self._settle(k, f))
            return fut


def _redirect(url: str, build: dict | None = None) -> RedirectResponse:
    headers = {"Cache-Control": "no-store"}
    if build:
        headers["X-Checksum-SHA256"] = build["sha256"]
        headers["X-Size"] = str(build["size"])
    return RedirectResponse(url, status_code=302, headers=headers)


@router.get("/download/{owner}/{name}/{version}")
async def download(owner: str, name: str, version: str, request: Request):
    st = request.app.state
    pid = f"{owner}/{name}"
    plugin = st.live.plugins().get(pid)
    rules = st.live.rules()
    if plugin is None:
        raise_if_moved(request, pid)
    if plugin is None or rules.mode(plugin) == "hidden":
        raise HTTPException(status_code=404, detail="no such plugin")
    served = rules.served_version(plugin)
    if version == "latest":
        version = served
    build = st.db.get_build(pid, version)
    if build is None and version != served:
        raise HTTPException(status_code=404, detail="no such version")

    if not is_bot(request.headers.get("user-agent")):
        day = datetime.now(timezone.utc).date().isoformat()
        st.db.count_download(pid, day, ip_hash(st.settings.ip_salt, day, client_ip(request)))

    if rules.mode(plugin) == "github":
        return _redirect(plugin.upstream_url)
    if build is None:
        if st.builds.cooling_down((plugin.id, plugin.version)):
            return _redirect(plugin.upstream_url)
        try:
            fut = st.builds.start(st.builder, plugin)
            # Waiting is async so a slow build never holds a worker thread; shield keeps the build running.
            build = await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(fut)), ON_DEMAND_TIMEOUT)
        except (FutureTimeout, asyncio.TimeoutError):
            log.warning("on-demand build of %s timed out; sending GitHub's file", pid)
            return _redirect(plugin.upstream_url)
        except Exception as e:
            log.warning("on-demand build of %s failed (%s); sending GitHub's file", pid, e)
            return _redirect(plugin.upstream_url)
        if not build:
            return _redirect(plugin.upstream_url)
    return _redirect(st.store.url_for(pid, build["filename"]), build)
