import base64
import subprocess
from pathlib import Path

import pytest

import korm.cli as cli
from korm.task import TASK_NAME, TaskError, install_task, uninstall_task


class FakeRun:
    def __init__(self, code=0):
        self.code = code
        self.calls = []

    def __call__(self, args, **kw):
        self.calls.append(args)
        return subprocess.CompletedProcess(args, self.code, stdout="", stderr="Отказано в доступе" if self.code else "")

    def script(self, i=0):
        args = self.calls[i]
        assert args[0].lower().startswith("powershell")
        assert "-NoProfile" in args and "-NonInteractive" in args
        return base64.b64decode(args[args.index("-EncodedCommand") + 1]).decode("utf-16-le")


REPO = Path(r"C:\Users\me\Documents\projects\korm")
PYW = Path(r"C:\Users\me\Documents\projects\korm\.venv\Scripts\pythonw.exe")


def test_install_task_command():
    run = FakeRun()
    install_task(REPO, PYW, run=run)
    s = run.script()
    assert "-AtLogOn" in s and "$env:USERNAME" in s and "PT1M" in s
    assert str(PYW) in s and "-m korm run --repo" in s and str(REPO) in s
    assert "-StartWhenAvailable" in s and "New-TimeSpan -Minutes 30" in s
    assert "Register-ScheduledTask" in s and "-Force" in s and TASK_NAME in s
    assert TASK_NAME == "korm — цены корма"


def test_paths_with_quote_are_escaped():
    run = FakeRun()
    install_task(Path(r"C:\Users\O'Neil\korm"), PYW, run=run)
    assert r"C:\Users\O''Neil\korm" in run.script()


def test_uninstall_task_command():
    run = FakeRun()
    uninstall_task(run=run)
    s = run.script()
    assert "Unregister-ScheduledTask" in s and "-Confirm:$false" in s and TASK_NAME in s


def test_powershell_error_raises():
    with pytest.raises(TaskError, match="Отказано"):
        install_task(REPO, PYW, run=FakeRun(code=1))


def test_cli_install_task_not_windows(monkeypatch, capsys):
    monkeypatch.setattr(cli, "is_windows", lambda: False)
    assert cli.main(["install-task"]) == 2
    assert "только для Windows" in capsys.readouterr().out


def test_cli_install_task_uses_pythonw_next_to_python(monkeypatch, capsys):
    seen = {}
    monkeypatch.setattr(cli, "is_windows", lambda: True)
    monkeypatch.setattr(cli, "install_task", lambda repo, pythonw: seen.update(repo=repo, pythonw=pythonw))
    assert cli.main(["install-task"]) == 0
    assert seen["repo"] == cli.DEFAULT_REPO and seen["pythonw"].name.lower() == "pythonw.exe"


def test_cli_uninstall_error_is_reported(monkeypatch, capsys):
    monkeypatch.setattr(cli, "is_windows", lambda: True)

    def boom():
        raise TaskError("нет такой задачи")
    monkeypatch.setattr(cli, "uninstall_task", boom)
    assert cli.main(["uninstall-task"]) == 1
    assert "нет такой задачи" in capsys.readouterr().out
