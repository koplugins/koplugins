"""GET /download/<owner>/<name>/<version>: count, then redirect to our zip (built on demand) or GitHub's file."""

from __future__ import annotations

import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from kop.api.common import client_ip, ip_hash, is_bot
from kop.models import Plugin

log = logging.getLogger("kop.downloads")

ON_DEMAND_TIMEOUT = 20.0
_executor = ThreadPoolExecutor(4, thread_name_prefix="on-demand")
_lock = threading.Lock()
_futures: dict[tuple[str, str], Future] = {}

router = APIRouter()


def _redirect(url: str, build: dict | None = None) -> RedirectResponse:
    headers = {"Cache-Control": "no-store"}
    if build:
        headers["X-Checksum-SHA256"] = build["sha256"]
        headers["X-Size"] = str(build["size"])
    return RedirectResponse(url, status_code=302, headers=headers)


def _build_future(builder, plugin: Plugin) -> Future:
    key = (plugin.id, plugin.version)
    with _lock:
        fut = _futures.get(key)
        if fut is None or fut.done():
            fut = _executor.submit(builder, plugin)
            _futures[key] = fut
            fut.add_done_callback(lambda f, k=key: _futures.pop(k, None) if _futures.get(k) is f else None)
        return fut


@router.get("/download/{owner}/{name}/{version}")
def download(owner: str, name: str, version: str, request: Request):
    st = request.app.state
    pid = f"{owner}/{name}"
    plugin = st.live.plugins().get(pid)
    rules = st.live.rules()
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
        try:
            build = _build_future(st.builder, plugin).result(timeout=ON_DEMAND_TIMEOUT)
        except FutureTimeout:
            log.warning("on-demand build of %s timed out; sending GitHub's file", pid)
            return _redirect(plugin.upstream_url)
        except Exception as e:
            log.warning("on-demand build of %s failed (%s); sending GitHub's file", pid, e)
            return _redirect(plugin.upstream_url)
        if not build:
            return _redirect(plugin.upstream_url)
    return _redirect(st.store.url_for(pid, build["filename"]), build)
