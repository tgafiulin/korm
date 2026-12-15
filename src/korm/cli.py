"""Командная строка: korm run | probe | install-task | uninstall-task."""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

from korm.catalog import SITES, SourceRef
from korm.gitpub import publish
from korm.runner import MINSK, RunDeps, is_online, make_fetchers, run
from korm.task import TASK_NAME, TaskError, install_task, uninstall_task

DEFAULT_REPO = Path(__file__).resolve().parents[2]


def setup_log(repo: Path) -> logging.Logger:
    log = logging.getLogger("korm")
    log.setLevel(logging.INFO)
    for h in list(log.handlers):
        log.removeHandler(h)
        h.close()
    (repo / "logs").mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(message)s", datefmt="%d.%m %H:%M")
    fh = TimedRotatingFileHandler(repo / "logs" / "collect.log", when="D", backupCount=30, encoding="utf-8")
    fh.setFormatter(fmt)
    log.addHandler(fh)
    if sys.stderr is not None:  # под pythonw консоли нет
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        log.addHandler(sh)
    return log


def _cmd_run(args) -> int:
    repo = Path(args.repo).resolve() if args.repo else DEFAULT_REPO
    log = setup_log(repo)
    deps = RunDeps(now=lambda: datetime.now(MINSK), sleep=time.sleep, online=is_online,
                   make_fetchers=make_fetchers, publish=publish, log=log)
    try:
        return run(repo, args.force, deps)
    except Exception:  # noqa: BLE001 — всё в лог, без стека в лицо владельцу
        log.exception("сбор упал с неожиданной ошибкой")
        return 1
    finally:
        for h in list(log.handlers):
            log.removeHandler(h)
            h.close()


def _cmd_probe(args) -> int:
    if args.site not in SITES or args.site == "ozon":
        print(f"неизвестная площадка: {args.site} (можно: {', '.join(s for s in SITES if s != 'ozon')})")
        return 2
    try:
        fields = json.loads(args.ref)
        ref = SourceRef(site=args.site, **fields)
    except (ValueError, TypeError) as e:
        print(f"не разобрать карточку: {e}")
        return 2
    fetchers, close = make_fetchers()
    try:
        offers = fetchers[args.site].fetch(ref, "probe", datetime.now(MINSK))
    except Exception as e:  # noqa: BLE001
        print(f"ошибка: {e!r}")
        return 1
    finally:
        close()
    for o in offers:
        price = o.price if o.price is not None else "—"
        stock = "в наличии" if o.in_stock else "нет в наличии"
        print(f"{o.shop}: {price} BYN, {stock}{', ' + o.note if o.note else ''} — {o.url}")
    if not offers:
        print("предложений нет")
    return 0


def is_windows() -> bool:
    return sys.platform == "win32"


def _cmd_install(args) -> int:
    if not is_windows():
        print("автозапуск — только для Windows")
        return 2
    repo = Path(args.repo).resolve() if args.repo else DEFAULT_REPO
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    try:
        install_task(repo, pythonw)
    except TaskError as e:
        print(f"не удалось создать задачу: {e}")
        return 1
    print(f"Готово: задача «{TASK_NAME}» запустит сбор через минуту после входа в Windows.")
    return 0


def _cmd_uninstall(args) -> int:
    if not is_windows():
        print("автозапуск — только для Windows")
        return 2
    try:
        uninstall_task()
    except TaskError as e:
        print(f"не удалось удалить задачу: {e}")
        return 1
    print(f"Задача «{TASK_NAME}» удалена.")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="korm", description="Цены на корм для приюта")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="собрать цены и опубликовать (не чаще раза в день)")
    r.add_argument("--force", action="store_true", help="собрать, даже если сегодня уже собирали")
    r.add_argument("--repo", help="папка проекта (по умолчанию — эта)")
    pr = sub.add_parser("probe", help="проверить одну карточку одной площадки")
    pr.add_argument("site")
    pr.add_argument("ref", help='карточка в JSON, например {"key": "adult_lambrice15"}')
    it = sub.add_parser("install-task", help="включить автозапуск при входе в Windows")
    it.add_argument("--repo", help="папка проекта (по умолчанию — эта)")
    sub.add_parser("uninstall-task", help="выключить автозапуск")
    args = p.parse_args(argv)
    if args.cmd == "run":
        return _cmd_run(args)
    if args.cmd == "probe":
        return _cmd_probe(args)
    if args.cmd == "install-task":
        return _cmd_install(args)
    return _cmd_uninstall(args)


if __name__ == "__main__":
    sys.exit(main())
