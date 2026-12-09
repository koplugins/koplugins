"""Dead-man's-switch pings (healthchecks.io). Monitoring never breaks a job."""

from __future__ import annotations

import logging
from typing import Literal

log = logging.getLogger("kop.health")


def ping(http, url: str, status: Literal["start", "success", "fail"], text: str = "") -> None:
    if not url:
        return
    base = url.rstrip("/")
    try:
        if status == "start":
            http.get(base + "/start", timeout=10)
        elif status == "success":
            http.get(base, timeout=10)
        else:
            http.post(base + "/fail", content=text[:10000], timeout=10)
    except Exception as e:
        log.warning("healthcheck ping failed: %s", e)
