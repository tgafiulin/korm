"""Публикация: коммит только данных файлов и git push (по SSH-ключу владельца)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Callable


class PublishError(Exception):
    """git не смог опубликовать; текст — вывод git."""


def _git_runner(repo: Path, run: Callable) -> Callable[..., subprocess.CompletedProcess]:
    extra = {}
    if sys.platform == "win32":
        extra["creationflags"] = subprocess.CREATE_NO_WINDOW  # без консольных окон под pythonw

    def git(*args: str) -> subprocess.CompletedProcess:
        return run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8",
                   errors="replace", **extra)
    return git


def publish(repo: Path, files: list[str], message: str, run=subprocess.run) -> bool:
    """True — опубликовано; False — нечего публиковать. Ошибка git → PublishError."""
    git = _git_runner(repo, run)

    def must(*args: str) -> subprocess.CompletedProcess:
        r = git(*args)
        if r.returncode != 0:
            raise PublishError(f"git {args[0]}: {(r.stderr or r.stdout or '').strip()}")
        return r

    def pull() -> None:
        r = git("pull", "--rebase", "--autostash")
        if r.returncode != 0:
            git("rebase", "--abort")  # не оставлять репозиторий посреди rebase; код не важен
            raise PublishError(f"git pull: {(r.stderr or r.stdout or '').strip()}")

    pull()
    must("add", "--", *files)
    if git("diff", "--cached", "--quiet", "--", *files).returncode == 0:
        return False
    must("commit", "-m", message, "--", *files)
    if git("push").returncode != 0:
        # скорее всего закладка Ozon успела обновить manual.json на GitHub
        pull()
        must("push")
    return True
