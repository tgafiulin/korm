"""Один запуск сбора: замок, «раз в день», ожидание сети, сбор, запись, публикация."""
from __future__ import annotations

import logging
import os
import socket
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

from korm.catalog import CatalogError, catalog_to_json, load_catalog
from korm.collect import collect, suspicious_prices
from korm.gitpub import PublishError
from korm.prices import dump_prices, load_prices, write_json
from korm.sources.base import Fetcher

MINSK = ZoneInfo("Europe/Minsk")
LOCK = ".korm.lock"
STALE_LOCK_S = 2 * 3600  # задача Планировщика живёт не больше 30 мин; старше — замок остался после сбоя
PRICES = "data/prices.json"
CATALOG_JSON = "data/catalog.json"


@dataclass
class RunDeps:
    now: Callable[[], datetime]
    sleep: Callable[[float], None]
    online: Callable[[], bool]
    make_fetchers: Callable[[], tuple[dict[str, Fetcher], Callable[[], None]]]
    publish: Callable[..., bool]
    log: logging.Logger


def wait_network(deps: RunDeps, timeout_s: float = 300, step_s: float = 15) -> bool:
    waited = 0.0
    while True:
        if deps.online():
            return True
        if waited >= timeout_s:
            return False
        step = min(step_s, timeout_s - waited)
        deps.sleep(step)
        waited += step


def _plural_price(n: int) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return "цена"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "цены"
    return "цен"


def _take_lock(path: Path) -> bool:
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            if time.time() - path.stat().st_mtime > STALE_LOCK_S:
                path.unlink()
                return _take_lock(path)
        except FileNotFoundError:
            return _take_lock(path)
        return False
    with os.fdopen(fd, "w") as f:
        f.write(str(os.getpid()))
    return True


def run(repo: Path, force: bool, deps: RunDeps) -> int:
    log = deps.log
    lock = Path(repo) / LOCK
    if not _take_lock(lock):
        log.info("уже идёт сбор (есть %s) — выхожу", LOCK)
        return 0
    try:
        return _run_locked(Path(repo), force, deps)
    finally:
        try:
            lock.unlink()
        except FileNotFoundError:
            pass


def _run_locked(repo: Path, force: bool, deps: RunDeps) -> int:
    log = deps.log
    try:
        catalog = load_catalog(repo / "catalog.toml")
    except CatalogError as e:
        log.error("ошибка в catalog.toml: %s", e)
        return 2

    try:
        previous = load_prices(repo / PRICES)
    except (ValueError, KeyError, TypeError) as e:
        log.warning("не удалось прочитать прошлый %s (%s) — собираю заново, без прошлых цен", PRICES, e)
        previous = None

    now = deps.now()
    if previous and not force and previous.collected_at.astimezone(MINSK).date() == now.astimezone(MINSK).date():
        log.info("уже собрано сегодня (%s) — выхожу", previous.collected_at.astimezone(MINSK).strftime("%H:%M"))
        return 0

    if not wait_network(deps):
        log.error("нет сети 5 минут — сбор отменён")
        return 1

    log.info("сбор начат%s", " (--force)" if force else "")
    fetchers, close = deps.make_fetchers()
    try:
        doc = collect(catalog, fetchers, previous, deps.now(), log=log)
    finally:
        close()

    for site, st in sorted(doc.sites.items()):
        if st.ok:
            log.info("%s: %d %s, ok", site, st.offers, _plural_price(st.offers))
        else:
            log.info("%s: ошибка %s (новых цен: %d, прошлые оставлены с их датой)", site, st.error, st.offers)

    for line in suspicious_prices(doc):
        log.warning(line)

    write_json(repo / PRICES, dump_prices(doc))
    write_json(repo / CATALOG_JSON, catalog_to_json(catalog))

    message = "цены " + doc.collected_at.astimezone(MINSK).strftime("%d.%m.%Y")
    try:
        published = deps.publish(repo, [PRICES, CATALOG_JSON], message)
    except PublishError as e:
        log.error("git: не опубликовано, файлы остались на диске, следующий запуск дошлёт: %s", e)
        return 1
    log.info("git: %s", "опубликовано" if published else "нечего публиковать")
    return 0


def is_online(host: str = "github.com", port: int = 443, timeout_s: float = 5.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def make_fetchers() -> tuple[dict[str, Fetcher], Callable[[], None]]:
    """Все площадки сбора. Новая площадка регистрируется здесь (и в catalog.SITES)."""
    from korm.sources.amd import AmdFetcher
    from korm.sources.http import Http
    from korm.sources.kormbosch import KormboschFetcher
    from korm.sources.lix import LixFetcher
    from korm.sources.onliner import OnlinerFetcher
    from korm.sources.stox import StoxFetcher
    from korm.sources.wildberries import PlaywrightPages, WildberriesFetcher
    from korm.sources.zoobazar import ZoobazarFetcher

    http = Http()
    pages = PlaywrightPages()
    fetchers: dict[str, Fetcher] = {
        "onliner": OnlinerFetcher(http),
        "lix": LixFetcher(http),
        "amd": AmdFetcher(http),
        "kormbosch": KormboschFetcher(http),
        "zoobazar": ZoobazarFetcher(http),
        "stox": StoxFetcher(http),
        "wildberries": WildberriesFetcher(pages),
    }

    def close() -> None:
        pages.close()
        http.close()
    return fetchers, close
