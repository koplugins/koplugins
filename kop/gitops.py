"""Commit and push data files from the server's checkout."""

from __future__ import annotations

import subprocess
from pathlib import Path


class Git:
    def __init__(self, repo_dir: str | Path):
        self.repo_dir = Path(repo_dir)

    def _git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=self.repo_dir, check=check, capture_output=True, text=True)

    def _has_remote(self) -> bool:
        return bool(self._git("remote", check=False).stdout.strip())

    def pull(self) -> None:
        if self._has_remote():
            self._git("pull", "--rebase", "--autostash", "-q")

    def commit_and_push(self, paths: list[str], message: str) -> None:
        self._git("add", "--", *paths)
        if self._git("diff", "--cached", "--quiet", check=False).returncode == 0:
            return
        self._git("commit", "-q", "-m", message)
        if self._has_remote():
            self._git("push", "-q")
