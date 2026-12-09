"""Command line: python -m kop <command>."""

from __future__ import annotations

import argparse
import logging
import sys


def _settings():
    from kop.config import Settings

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr)
    return Settings.from_env()


def cmd_crawl(_args) -> int:
    from datetime import datetime, timezone

    import httpx

    from kop.crawl import run_crawl
    from kop.github import GitHubClient
    from kop.gitops import Git
    from kop.health import ping

    s = _settings()
    with httpx.Client() as http:
        ping(http, s.hc_crawl, "start")
        try:
            res = run_crawl(s, GitHubClient(s.github_token), datetime.now(timezone.utc), Git(s.repo_dir))
        except Exception as e:
            logging.exception("crawl failed")
            ping(http, s.hc_crawl, "fail", f"{type(e).__name__}: {e}")
            return 1
        if res.aborted:
            logging.error(res.aborted)
            ping(http, s.hc_crawl, "fail", res.aborted)
            return 1
        print(f"listed={res.listed} featured={res.featured} known={res.known} new={len(res.new_ids)}")
        ping(http, s.hc_crawl, "success")
    return 0


def cmd_hosting(args) -> int:
    from kop.gitops import Git
    from kop.hosting import run_hosting

    s = _settings()
    return run_hosting(s, args.action, args.plugin, args.version, Git(s.repo_dir))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kop")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("crawl", help="crawl GitHub and rewrite data/catalog.json (weekly)").set_defaults(func=cmd_crawl)
    h = sub.add_parser("hosting", help="stop/resume hosting, hide/unhide, pin/unpin a plugin")
    from kop.hosting import ACTIONS
    h.add_argument("action", choices=ACTIONS)
    h.add_argument("plugin", help="owner/name")
    h.add_argument("version", nargs="?")
    h.set_defaults(func=cmd_hosting)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
