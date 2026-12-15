import logging
import os
import shutil
import time
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from korm.gitpub import PublishError
from korm.prices import PricesDoc, dump_prices, load_prices, write_json
from korm.runner import RunDeps, run, wait_network
from korm.sources.base import Offer

MINSK = ZoneInfo("Europe/Minsk")
NOW = datetime(2026, 12, 16, 9, 0, tzinfo=MINSK)
FIX = Path(__file__).parent / "fixtures"


class Fixed:
    def fetch(self, ref, slot, now):
        return [Offer(slot=slot, site=ref.site, shop="X", price=Decimal("10.00"), in_stock=True,
                      url=ref.url or "https://x/", checked_at=now)]


@pytest.fixture
def tmp_repo(tmp_path):
    shutil.copy(FIX / "catalog_small.toml", tmp_path / "catalog.toml")
    return tmp_path


def make_deps(online=lambda: True, publish_result=True, publish_error=None, fetch_error=None):
    rec = {"publish": [], "slept": [], "online": 0, "fetchers": 0, "closed": 0}

    def _online():
        rec["online"] += 1
        return online()

    def make_fetchers():
        rec["fetchers"] += 1
        f = Fixed()
        if fetch_error:
            class Bad:
                def fetch(self, *a):
                    raise fetch_error
            f = Bad()
        return {"onliner": f, "lix": f, "wildberries": f, "kormbosch": f}, lambda: rec.__setitem__("closed", rec["closed"] + 1)

    def publish(repo, files, message):
        rec["publish"].append((repo, files, message))
        if publish_error:
            raise publish_error
        return publish_result

    deps = RunDeps(now=lambda: NOW, sleep=rec["slept"].append, online=_online, make_fetchers=make_fetchers,
                   publish=publish, log=logging.getLogger("korm.test"))
    deps.rec = rec
    return deps


def write_prev(repo, collected_at):
    write_json(repo / "data" / "prices.json", dump_prices(PricesDoc(collected_at=collected_at, sites={}, offers=())))


def test_collects_writes_and_publishes(tmp_repo):
    deps = make_deps()
    assert run(tmp_repo, False, deps) == 0
    doc = load_prices(tmp_repo / "data" / "prices.json")
    assert doc.collected_at == NOW and len(doc.offers) == 5
    assert (tmp_repo / "data" / "catalog.json").exists()
    assert deps.rec["publish"] == [(tmp_repo, ["data/prices.json", "data/catalog.json"], "цены 16.12.2026")]
    assert deps.rec["closed"] == 1
    assert not (tmp_repo / ".korm.lock").exists()


def test_already_collected_today_exits_without_network(tmp_repo, caplog):
    write_prev(tmp_repo, NOW.replace(hour=7))
    deps = make_deps()
    with caplog.at_level(logging.INFO, logger="korm.test"):
        assert run(tmp_repo, False, deps) == 0
    assert deps.rec["online"] == 0 and deps.rec["fetchers"] == 0 and deps.rec["publish"] == []
    assert "уже собрано сегодня" in caplog.text


def test_collected_yesterday_in_minsk_collects(tmp_repo):
    # 23:30 UTC 15.12 = 02:30 16.12 по Минску → сегодня; 20:30 UTC 15.12 = 23:30 15.12 по Минску → вчера
    write_prev(tmp_repo, datetime(2026, 12, 15, 20, 30, tzinfo=ZoneInfo("UTC")))
    deps = make_deps()
    run(tmp_repo, False, deps)
    assert deps.rec["fetchers"] == 1


def test_force_collects_again(tmp_repo):
    write_prev(tmp_repo, NOW.replace(hour=7))
    deps = make_deps()
    assert run(tmp_repo, True, deps) == 0
    assert deps.rec["fetchers"] == 1 and len(deps.rec["publish"]) == 1


def test_no_network_after_300s_exits_1_without_publish(tmp_repo):
    deps = make_deps(online=lambda: False)
    assert run(tmp_repo, False, deps) == 1
    assert deps.rec["publish"] == [] and deps.rec["fetchers"] == 0
    assert sum(deps.rec["slept"]) == 300


def test_wait_network_returns_when_online():
    answers = iter([False, False, True])
    deps = make_deps(online=lambda: next(answers))
    assert wait_network(deps, timeout_s=300, step_s=15) is True
    assert deps.rec["slept"] == [15, 15]


def test_lock_taken_exits_0(tmp_repo, caplog):
    (tmp_repo / ".korm.lock").write_text("1")
    deps = make_deps()
    with caplog.at_level(logging.INFO, logger="korm.test"):
        assert run(tmp_repo, True, deps) == 0
    assert deps.rec["fetchers"] == 0 and "уже идёт сбор" in caplog.text
    assert (tmp_repo / ".korm.lock").exists()  # чужой замок не трогаем


def test_old_lock_after_crash_is_taken_over(tmp_repo):
    lock = tmp_repo / ".korm.lock"
    lock.write_text("1")
    old = time.time() - 3 * 3600
    os.utime(lock, (old, old))
    deps = make_deps()
    assert run(tmp_repo, True, deps) == 0
    assert deps.rec["fetchers"] == 1 and not lock.exists()


def test_bad_catalog_exits_2_before_network(tmp_repo, caplog):
    (tmp_repo / "catalog.toml").write_text('[[line]]\nid = "x"\n', encoding="utf-8")
    deps = make_deps()
    with caplog.at_level(logging.INFO, logger="korm.test"):
        assert run(tmp_repo, True, deps) == 2
    assert deps.rec["online"] == 0 and deps.rec["fetchers"] == 0
    assert "catalog.toml" in caplog.text
    assert not (tmp_repo / ".korm.lock").exists()


def test_publish_error_logged_files_kept(tmp_repo, caplog):
    deps = make_deps(publish_error=PublishError("rejected"))
    with caplog.at_level(logging.INFO, logger="korm.test"):
        assert run(tmp_repo, True, deps) == 1
    assert (tmp_repo / "data" / "prices.json").exists()
    assert "rejected" in caplog.text


def test_browser_closed_even_on_error(tmp_repo):
    deps = make_deps()
    orig = deps.make_fetchers

    def broken():
        fetchers, close = orig()
        return {"onliner": None}, close  # None.fetch → AttributeError внутри collect — он не падает
    deps.make_fetchers = broken
    run(tmp_repo, True, deps)
    assert deps.rec["closed"] == 1

    deps2 = make_deps()

    def crash(*a, **k):
        raise KeyboardInterrupt
    import korm.runner as runner
    old = runner.collect
    runner.collect = crash
    try:
        with pytest.raises(KeyboardInterrupt):
            run(tmp_repo, True, deps2)
    finally:
        runner.collect = old
    assert deps2.rec["closed"] == 1
    assert not (tmp_repo / ".korm.lock").exists()


def test_site_lines_in_log(tmp_repo, caplog):
    from korm.sources.base import SourceError
    deps = make_deps(fetch_error=SourceError("blocked"))
    with caplog.at_level(logging.INFO, logger="korm.test"):
        run(tmp_repo, True, deps)
    assert "lix: ошибка blocked" in caplog.text


def test_site_ok_line_in_log(tmp_repo, caplog):
    deps = make_deps()
    with caplog.at_level(logging.INFO, logger="korm.test"):
        run(tmp_repo, True, deps)
    assert "onliner: 2 цены, ok" in caplog.text
    assert "lix: 1 цена, ok" in caplog.text


def test_corrupt_previous_prices_does_not_stop_collection(tmp_repo):
    (tmp_repo / "data").mkdir()
    (tmp_repo / "data" / "prices.json").write_text("{oops", encoding="utf-8")
    deps = make_deps()
    assert run(tmp_repo, False, deps) == 0
    assert deps.rec["fetchers"] == 1


def test_suspicious_prices_go_to_log(tmp_repo, caplog):
    deps = make_deps()
    orig = deps.make_fetchers

    class Cheap:
        def fetch(self, ref, slot, now):
            price = "1.00" if ref.site == "wildberries" else "10.00"
            return [Offer(slot=slot, site=ref.site, shop=s, price=Decimal(price), in_stock=True,
                          url=f"https://x/{s}", checked_at=now)
                    for s in (["W"] if ref.site == "wildberries" else ["A", "B"])]

    deps.make_fetchers = lambda: ({k: Cheap() for k in orig()[0]}, orig()[1])
    with caplog.at_level(logging.INFO, logger="korm.test"):
        run(tmp_repo, True, deps)
    assert "подозрительно низкая цена" in caplog.text and "https://x/W" in caplog.text
