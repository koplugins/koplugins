"""Publish the weekly batch: every content doc must pass its checks, then commit and push content/."""

from __future__ import annotations

from kop.content import check_content


def publish(settings, message: str, git) -> list[str]:
    git.pull()
    problems = check_content(settings)
    if problems:
        return problems
    git.commit_and_push(["content"], message)
    return []
