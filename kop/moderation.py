"""Owner tools for reviews: list what's new, hide, reply."""

from __future__ import annotations

import time
from datetime import datetime, timezone

from kop.db import DB


def list_new(db: DB, days: int, now: datetime | None) -> list[dict]:
    ts = (now.timestamp() if now else time.time()) - days * 86400
    return db.reviews_since(int(ts))


def format_review(r: dict) -> str:
    when = datetime.fromtimestamp(r["updated_at"], timezone.utc).strftime("%Y-%m-%d")
    head = f"#{r['id']} {r['plugin_id']} ★{r['stars']} [{r['lang']}] {r['version']} {when} by {r['display_name']}"
    if r.get("hidden"):
        head += " [hidden]"
    lines = [head, f"  {r['text']}" if r["text"] else "  (no text)"]
    if r.get("reply"):
        lines.append(f"  reply: {r['reply']['text']}")
    return "\n".join(lines)
