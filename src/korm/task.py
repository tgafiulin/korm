"""Автозапуск: задача Планировщика Windows «при входе в систему» (для текущего пользователя)."""
from __future__ import annotations

import base64
import subprocess
import sys
from pathlib import Path

TASK_NAME = "korm — цены корма"


class TaskError(Exception):
    """PowerShell не смог создать или удалить задачу."""


def _q(s: str) -> str:
    """Строка в одинарных кавычках PowerShell."""
    return "'" + str(s).replace("'", "''") + "'"


def _powershell(script: str, run) -> None:
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    extra = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    r = run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-EncodedCommand", encoded], capture_output=True, text=True, encoding="utf-8", errors="replace", **extra)
    if r.returncode != 0:
        raise TaskError((r.stderr or r.stdout or "").strip() or f"PowerShell вернул {r.returncode}")


def install_task(repo: Path, pythonw: Path, run=subprocess.run) -> None:
    argument = f'-m korm run --repo "{repo}"'
    script = "\n".join([
        "$ErrorActionPreference = 'Stop'",
        f"$a = New-ScheduledTaskAction -Execute {_q(pythonw)} -Argument {_q(argument)} -WorkingDirectory {_q(repo)}",
        "$t = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME",
        "$t.Delay = 'PT1M'",
        "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
        "-ExecutionTimeLimit (New-TimeSpan -Minutes 30)",
        f"Register-ScheduledTask -TaskName {_q(TASK_NAME)} -Action $a -Trigger $t -Settings $s "
        "-Description 'Сбор цен на корм для приюта (проект korm)' -Force | Out-Null",
    ])
    _powershell(script, run)


def uninstall_task(run=subprocess.run) -> None:
    _powershell("$ErrorActionPreference = 'Stop'\n"
                f"Unregister-ScheduledTask -TaskName {_q(TASK_NAME)} -Confirm:$false", run)
