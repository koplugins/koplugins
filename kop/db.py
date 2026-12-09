"""SQLite storage: accounts, sessions, reviews, owner replies, download counts and builds."""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from kop.packaging import Package

SESSION_DAYS = 180

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  provider TEXT NOT NULL,
  sub TEXT NOT NULL,
  display_name TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL,
  UNIQUE(provider, sub)
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  plugin_id TEXT NOT NULL,
  stars INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5),
  text TEXT NOT NULL DEFAULT '',
  lang TEXT NOT NULL,
  version TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL,
  hidden INTEGER NOT NULL DEFAULT 0,
  UNIQUE(user_id, plugin_id)
);
CREATE INDEX IF NOT EXISTS reviews_plugin ON reviews(plugin_id);
CREATE TABLE IF NOT EXISTS replies (
  review_id INTEGER PRIMARY KEY REFERENCES reviews(id) ON DELETE CASCADE,
  text TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS downloads (
  plugin_id TEXT NOT NULL,
  day TEXT NOT NULL,
  ip_hash TEXT NOT NULL,
  PRIMARY KEY (plugin_id, day, ip_hash)
);
CREATE TABLE IF NOT EXISTS builds (
  plugin_id TEXT NOT NULL,
  version TEXT NOT NULL,
  filename TEXT NOT NULL,
  folder TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  size INTEGER NOT NULL,
  built_at TEXT NOT NULL,
  PRIMARY KEY (plugin_id, version)
);
"""

REVIEW_COLS = "r.id, r.plugin_id, r.stars, r.text, r.lang, r.version, r.created_at, r.updated_at, r.hidden, u.display_name"


@dataclass
class Rating:
    avg: float
    count: int
    dist: list[int]  # counts for 1..5 stars


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class DB:
    def __init__(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)

    def _q(self, sql: str, args=()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(sql, args).fetchall()

    def _x(self, sql: str, args=()) -> sqlite3.Cursor:
        with self.lock:
            return self.conn.execute(sql, args)

    # accounts and sessions -------------------------------------------------

    def upsert_user(self, provider: str, sub: str) -> tuple[int, bool]:
        cur = self._x("INSERT OR IGNORE INTO users(provider, sub, created_at) VALUES (?, ?, ?)",
                      (provider, sub, int(time.time())))
        uid = self._q("SELECT id FROM users WHERE provider=? AND sub=?", (provider, sub))[0][0]
        return uid, cur.rowcount == 1

    def set_display_name(self, user_id: int, name: str) -> None:
        self._x("UPDATE users SET display_name=? WHERE id=?", (name, user_id))

    def user(self, user_id: int) -> dict | None:
        rows = self._q("SELECT id, provider, display_name, created_at FROM users WHERE id=?", (user_id,))
        return dict(rows[0]) if rows else None

    def new_session(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        self._x("INSERT INTO sessions(token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                (_hash(token), user_id, int(time.time()) + SESSION_DAYS * 86400))
        return token

    def session_user(self, token: str | None) -> dict | None:
        if not token:
            return None
        rows = self._q("SELECT u.id, u.provider, u.display_name FROM sessions s JOIN users u ON u.id = s.user_id "
                       "WHERE s.token_hash=? AND s.expires_at > ?", (_hash(token), int(time.time())))
        return dict(rows[0]) if rows else None

    def end_session(self, token: str | None) -> None:
        if token:
            self._x("DELETE FROM sessions WHERE token_hash=?", (_hash(token),))

    def delete_user(self, user_id: int) -> None:
        self._x("DELETE FROM users WHERE id=?", (user_id,))

    # reviews ---------------------------------------------------------------

    def put_review(self, user_id: int, plugin_id: str, stars: int, text: str, lang: str, version: str) -> None:
        now = int(time.time())
        self._x(
            "INSERT INTO reviews(user_id, plugin_id, stars, text, lang, version, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(user_id, plugin_id) DO UPDATE SET "
            "stars=excluded.stars, text=excluded.text, lang=excluded.lang, version=excluded.version, "
            "updated_at=excluded.updated_at",
            (user_id, plugin_id, stars, text, lang, version, now, now),
        )

    def delete_review(self, user_id: int, plugin_id: str) -> None:
        self._x("DELETE FROM reviews WHERE user_id=? AND plugin_id=?", (user_id, plugin_id))

    def _with_reply(self, rows) -> list[dict]:
        out = []
        for row in rows:
            d = dict(row)
            d["hidden"] = bool(d["hidden"])
            rep = self._q("SELECT text, created_at FROM replies WHERE review_id=?", (d["id"],))
            d["reply"] = dict(rep[0]) if rep else None
            out.append(d)
        return out

    def reviews_for(self, plugin_id: str) -> list[dict]:
        return self._with_reply(self._q(
            f"SELECT {REVIEW_COLS} FROM reviews r JOIN users u ON u.id = r.user_id "
            "WHERE r.plugin_id=? AND r.hidden=0 ORDER BY r.updated_at DESC, r.id DESC", (plugin_id,)))

    def my_review(self, user_id: int, plugin_id: str) -> dict | None:
        rows = self._with_reply(self._q(
            f"SELECT {REVIEW_COLS} FROM reviews r JOIN users u ON u.id = r.user_id "
            "WHERE r.user_id=? AND r.plugin_id=?", (user_id, plugin_id)))
        return rows[0] if rows else None

    def review(self, review_id: int) -> dict | None:
        rows = self._with_reply(self._q(
            f"SELECT {REVIEW_COLS} FROM reviews r JOIN users u ON u.id = r.user_id WHERE r.id=?", (review_id,)))
        return rows[0] if rows else None

    def ratings(self) -> dict[str, Rating]:
        out: dict[str, list[int]] = {}
        for pid, stars, n in self._q("SELECT plugin_id, stars, COUNT(*) FROM reviews WHERE hidden=0 GROUP BY plugin_id, stars"):
            out.setdefault(pid, [0] * 5)[stars - 1] = n
        result = {}
        for pid, dist in out.items():
            count = sum(dist)
            result[pid] = Rating(round(sum((i + 1) * n for i, n in enumerate(dist)) / count, 1), count, dist)
        return result

    def set_hidden(self, review_id: int, hidden: bool) -> None:
        self._x("UPDATE reviews SET hidden=? WHERE id=?", (int(hidden), review_id))

    def reply(self, review_id: int, text: str) -> None:
        self._x("INSERT INTO replies(review_id, text, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(review_id) DO UPDATE SET text=excluded.text, created_at=excluded.created_at",
                (review_id, text, int(time.time())))

    def reviews_since(self, ts: int) -> list[dict]:
        return self._with_reply(self._q(
            f"SELECT {REVIEW_COLS} FROM reviews r JOIN users u ON u.id = r.user_id "
            "WHERE r.updated_at >= ? ORDER BY r.updated_at DESC, r.id DESC", (ts,)))

    def rename_plugin(self, old: str, new: str) -> None:
        """Move everything stored under a plugin id to its new id (the repo was renamed or transferred)."""
        with self.lock:
            for table in ("reviews", "downloads", "builds"):
                self.conn.execute(f"UPDATE OR IGNORE {table} SET plugin_id=? WHERE plugin_id=?", (new, old))
                self.conn.execute(f"DELETE FROM {table} WHERE plugin_id=?", (old,))

    # downloads -------------------------------------------------------------

    def count_download(self, plugin_id: str, day: str, ip_hash: str) -> bool:
        cur = self._x("INSERT OR IGNORE INTO downloads(plugin_id, day, ip_hash) VALUES (?, ?, ?)", (plugin_id, day, ip_hash))
        return cur.rowcount == 1

    def download_totals(self) -> dict[str, int]:
        return {pid: n for pid, n in self._q("SELECT plugin_id, COUNT(*) FROM downloads GROUP BY plugin_id")}

    def weekly_downloads(self, today: date, weeks: int = 12) -> dict[str, list[int]]:
        out: dict[str, list[int]] = {}
        for pid, day, n in self._q("SELECT plugin_id, day, COUNT(*) FROM downloads GROUP BY plugin_id, day"):
            idx = (today - date.fromisoformat(day)).days // 7
            if 0 <= idx < weeks:
                out.setdefault(pid, [0] * weeks)[weeks - 1 - idx] += n
        return out

    # builds ----------------------------------------------------------------

    def add_build(self, plugin_id: str, version: str, pkg: Package, built_at: str) -> None:
        self._x("INSERT OR REPLACE INTO builds(plugin_id, version, filename, folder, sha256, size, built_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (plugin_id, version, pkg.filename, pkg.folder, pkg.sha256, pkg.size, built_at))

    def get_build(self, plugin_id: str, version: str) -> dict | None:
        rows = self._q("SELECT * FROM builds WHERE plugin_id=? AND version=?", (plugin_id, version))
        return dict(rows[0]) if rows else None

    def builds_for(self, plugin_id: str) -> list[dict]:
        return [dict(r) for r in self._q("SELECT * FROM builds WHERE plugin_id=? ORDER BY built_at DESC, rowid DESC", (plugin_id,))]

    def all_builds(self) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for r in self._q("SELECT * FROM builds ORDER BY built_at DESC, rowid DESC"):
            out.setdefault(r["plugin_id"], []).append(dict(r))
        return out

    def remove_build(self, plugin_id: str, version: str) -> None:
        self._x("DELETE FROM builds WHERE plugin_id=? AND version=?", (plugin_id, version))
