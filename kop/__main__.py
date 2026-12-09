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


def cmd_releases(_args) -> int:
    from datetime import datetime, timezone

    import httpx

    from kop.db import DB
    from kop.github import GitHubClient
    from kop.health import ping
    from kop.hosting import HostingRules
    from kop.prepare import prepare, refresh_featured
    from kop.store import FileStore

    s = _settings()
    with httpx.Client() as http:
        ping(http, s.hc_releases, "start")
        try:
            gh = GitHubClient(s.github_token)
            plugins = refresh_featured(s, gh)
            rep = prepare(plugins, HostingRules.load(s.data_dir / "hosting.json"), gh, FileStore(s.files_dir),
                          DB(s.db_path), datetime.now(timezone.utc))
        except Exception as e:
            logging.exception("releases failed")
            ping(http, s.hc_releases, "fail", f"{type(e).__name__}: {e}")
            return 1
        print(f"built={len(rep.built)} failed={len(rep.failed)}")
        if rep.failed:
            ping(http, s.hc_releases, "fail", "\n".join(f"{k}: {v}" for k, v in rep.failed.items()))
            return 1
        ping(http, s.hc_releases, "success")
    return 0


def cmd_reviews(args) -> int:
    from kop.db import DB
    from kop.moderation import format_review, list_new

    db = DB(_settings().db_path)
    if args.action == "new":
        rows = list_new(db, args.days, None)
        for r in rows:
            print(format_review(r))
        print(f"{len(rows)} reviews in the last {args.days} days")
        return 0
    if db.review(args.id) is None:
        print(f"no review #{args.id}")
        return 1
    if args.action in ("hide", "unhide"):
        db.set_hidden(args.id, args.action == "hide")
    else:
        db.reply(args.id, " ".join(args.text))
    print(format_review(db.review(args.id)))
    return 0


def cmd_check_content(args) -> int:
    from pathlib import Path

    from kop.content import check_content

    problems = check_content(_settings(), [Path(p) for p in args.paths] or None)
    for p in problems:
        print(f"PROBLEM: {p}")
    print("content check: OK" if not problems else f"content check: {len(problems)} problems")
    return 1 if problems else 0


def cmd_dev(args) -> int:
    from kop.dev import dev

    dev(_settings(), args.port)
    return 0


def cmd_update(_args) -> int:
    from datetime import datetime, timezone

    import httpx

    from kop.deploy import update
    from kop.gitops import Git
    from kop.health import ping

    s = _settings()
    with httpx.Client() as http:
        ping(http, s.hc_update, "start")
        try:
            res = update(s, datetime.now(timezone.utc), http, Git(s.repo_dir))
        except Exception as e:
            logging.exception("update failed")
            ping(http, s.hc_update, "fail", f"{type(e).__name__}: {e}")
            return 1
        if not res.switched:
            for p in res.problems[:50]:
                print(f"PROBLEM: {p}")
            ping(http, s.hc_update, "fail", "\n".join(res.problems[:50]))
            print(f"site not switched: {len(res.problems)} problems; the previous build stays live")
            return 1
        print(f"site switched; {len(res.submitted)} new URLs sent to IndexNow")
        ping(http, s.hc_update, "success")
    return 0


def cmd_check_site(args) -> int:
    from pathlib import Path

    from kop.site.check import check_site

    problems = check_site(Path(args.out))
    for p in problems:
        print(f"PROBLEM: {p}")
    print("site check: OK" if not problems else f"site check: {len(problems)} problems")
    return 1 if problems else 0


def cmd_queue(args) -> int:
    import hashlib

    from kop.catalog import read_catalog
    from kop.content import load_content
    from kop.github import GitHubClient
    from kop.weekly import next_queue

    s = _settings()
    plugins = read_catalog(s.data_dir / "catalog.json")
    content = load_content(s.content_dir)
    gh = GitHubClient(s.github_token)
    shas = {}
    for p in plugins:
        if (content.plugin(p.id, "en") or {}).get("approved") is True:
            text = gh.readme(p.details.owner, p.details.name) or ""
            shas[p.id] = hashlib.sha256(text.encode()).hexdigest()
    for pid in next_queue(plugins, content, shas, args.n):
        print(pid)
    return 0


def cmd_factsheet(args) -> int:
    import json
    from pathlib import Path

    from kop.catalog import read_catalog
    from kop.content import validate
    from kop.factsheet import render_factsheet
    from kop.github import GitHubClient

    s = _settings()
    by_id = {p.id: p for p in read_catalog(s.data_dir / "catalog.json")}
    denylist = json.loads((s.data_dir / "denylist.json").read_text())
    paths = [Path(p) for p in args.paths] or sorted(s.content_dir.glob("plugins/*/*/en.json"))
    gh = GitHubClient(s.github_token)
    problems = 0
    for path in paths:
        doc = json.loads(path.read_text())
        p = by_id.get(doc.get("id", ""))
        readme = gh.readme(p.details.owner, p.details.name) if p else None
        errs = validate(doc, "plugin", "en", readme, denylist)
        print(render_factsheet(doc))
        if readme is None:
            print("(README not fetched: copy check skipped)")
        for e in errs:
            print(f"PROBLEM: {e}")
        problems += len(errs)
        print("-" * 60)
    return 1 if problems else 0


def cmd_notices(args) -> int:
    import json

    from kop.catalog import read_catalog
    from kop.gitops import Git
    from kop.hosting import HostingRules
    from kop.weekly import draft_notices

    s = _settings()
    path = s.data_dir / "notices.json"
    data = json.loads(path.read_text()) if path.exists() else {"sent": []}
    if args.mark_sent:
        if args.mark_sent not in data["sent"]:
            data["sent"].append(args.mark_sent)
        path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
        Git(s.repo_dir).commit_and_push(["data/notices.json"], f"notices: sent {args.mark_sent}")
        print(f"marked {args.mark_sent} as sent")
        return 0
    drafts = draft_notices(read_catalog(s.data_dir / "catalog.json"), HostingRules.load(s.data_dir / "hosting.json"),
                           set(data["sent"]), args.n)
    out = s.repo_dir / "drafts" / "notices"
    out.mkdir(parents=True, exist_ok=True)
    for pid, body in drafts.items():
        (out / (pid.replace("/", "__") + ".md")).write_text(body)
        print(pid)
    print(f"{len(drafts)} drafts in {out}")
    return 0


def cmd_publish(args) -> int:
    from kop.gitops import Git
    from kop.publish import publish

    s = _settings()
    problems = publish(s, args.message, Git(s.repo_dir))
    for p in problems:
        print(f"PROBLEM: {p}")
    print("published" if not problems else f"not published: {len(problems)} problems")
    return 1 if problems else 0


def cmd_backup(_args) -> int:
    from datetime import datetime, timezone

    import httpx

    from kop.backup import backup
    from kop.health import ping

    s = _settings()
    with httpx.Client() as http:
        try:
            path = backup(s, datetime.now(timezone.utc))
        except Exception as e:
            logging.exception("backup failed")
            ping(http, s.hc_backup, "fail", f"{type(e).__name__}: {e}")
            return 1
        print(f"backup written: {path}")
        ping(http, s.hc_backup, "success")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kop")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("crawl", help="crawl GitHub and rewrite data/catalog.json (weekly)").set_defaults(func=cmd_crawl)
    sub.add_parser("releases", help="package new releases of featured plugins (daily)").set_defaults(func=cmd_releases)
    rv = sub.add_parser("reviews", help="moderate reviews").add_subparsers(dest="action", required=True)
    n = rv.add_parser("new", help="list recent reviews")
    n.add_argument("--days", type=int, default=7)
    n.set_defaults(func=cmd_reviews)
    for action in ("hide", "unhide"):
        a = rv.add_parser(action)
        a.add_argument("id", type=int)
        a.set_defaults(func=cmd_reviews)
    rp = rv.add_parser("reply", help="add or replace the owner's reply")
    rp.add_argument("id", type=int)
    rp.add_argument("text", nargs="+")
    rp.set_defaults(func=cmd_reviews)
    sub.add_parser("update", help="pull, build, check and switch the live site").set_defaults(func=cmd_update)
    cs = sub.add_parser("check-site", help="check a built site folder")
    cs.add_argument("out")
    cs.set_defaults(func=cmd_check_site)
    q = sub.add_parser("queue", help="plugins to write up next")
    q.add_argument("--n", type=int, default=25)
    q.set_defaults(func=cmd_queue)
    f = sub.add_parser("factsheet", help="one screen of claims per plugin doc, plus problems")
    f.add_argument("paths", nargs="*")
    f.set_defaults(func=cmd_factsheet)
    nt = sub.add_parser("notices", help="draft notices for authors of unlicensed plugins we host")
    nt.add_argument("--n", type=int, default=25)
    nt.add_argument("--mark-sent", metavar="ID")
    nt.set_defaults(func=cmd_notices)
    pb = sub.add_parser("publish", help="check all content, then commit and push content/")
    pb.add_argument("-m", "--message", default="content: weekly batch")
    pb.set_defaults(func=cmd_publish)
    sub.add_parser("backup", help="back up the database (daily), copy off the server if BACKUP_REMOTE is set").set_defaults(func=cmd_backup)
    dv = sub.add_parser("dev", help="local preview of the site and API, drafts included")
    dv.add_argument("--port", type=int, default=8000)
    dv.set_defaults(func=cmd_dev)
    cc = sub.add_parser("check-content", help="check content docs and translations")
    cc.add_argument("paths", nargs="*")
    cc.set_defaults(func=cmd_check_content)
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
