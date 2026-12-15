import subprocess

import pytest

from korm.gitpub import PublishError, publish

FILES = ["data/prices.json", "data/catalog.json"]


class FakeGit:
    """Записывает вызовы git; коды ответа задаются по подкоманде (по очереди)."""
    def __init__(self, **codes):
        self.calls = []
        self.codes = {k: list(v) for k, v in codes.items()}

    def __call__(self, args, **kw):
        assert args[0] == "git"
        self.calls.append(args)
        sub = args[1]
        if sub == "diff":
            sub = "diff"
        queue = self.codes.get(sub)
        code = queue.pop(0) if queue else 0
        return subprocess.CompletedProcess(args, code, stdout="", stderr=f"{sub} ошибка" if code else "")

    def subcommands(self):
        return [c[1] for c in self.calls]


@pytest.fixture
def fake_git():
    return FakeGit(diff=[1])  # по умолчанию: есть изменения


def test_publish_commits_only_given_files(fake_git, tmp_path):
    assert publish(tmp_path, FILES, "цены 16.12.2026", run=fake_git) is True
    assert fake_git.subcommands() == ["pull", "add", "diff", "commit", "push"]
    add = fake_git.calls[1]
    assert add == ["git", "add", "--", *FILES]
    commit = fake_git.calls[3]
    assert commit[:4] == ["git", "commit", "-m", "цены 16.12.2026"] and commit[4:] == ["--", *FILES]
    assert all("-A" not in c and "." not in c and "--all" not in c for c in fake_git.calls)
    assert fake_git.calls[0] == ["git", "pull", "--rebase", "--autostash"]


def test_publish_nothing_changed_returns_false(tmp_path):
    git = FakeGit(diff=[0])
    assert publish(tmp_path, FILES, "m", run=git) is False
    assert "commit" not in git.subcommands() and "push" not in git.subcommands()


def test_push_rejected_then_rebased_and_retried(tmp_path):
    git = FakeGit(diff=[1], push=[1, 0])
    assert publish(tmp_path, FILES, "m", run=git) is True
    assert git.subcommands() == ["pull", "add", "diff", "commit", "push", "pull", "push"]


def test_push_fails_twice_raises(tmp_path):
    git = FakeGit(diff=[1], push=[1, 1])
    with pytest.raises(PublishError, match="push ошибка"):
        publish(tmp_path, FILES, "m", run=git)


def test_pull_failure_raises(tmp_path):
    git = FakeGit(pull=[1])
    with pytest.raises(PublishError, match="pull ошибка"):
        publish(tmp_path, FILES, "m", run=git)


def test_failed_rebase_is_aborted(tmp_path):
    git = FakeGit(diff=[1], push=[1], pull=[0, 1])
    with pytest.raises(PublishError):
        publish(tmp_path, FILES, "m", run=git)
    assert git.calls[-1] == ["git", "rebase", "--abort"]


def test_first_pull_failure_is_aborted_too(tmp_path):
    git = FakeGit(pull=[1])
    with pytest.raises(PublishError):
        publish(tmp_path, FILES, "m", run=git)
    assert git.calls[-1] == ["git", "rebase", "--abort"]
