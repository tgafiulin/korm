import json
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from korm.prices import PricesDoc, SiteStatus, dump_prices, load_prices, write_json
from korm.sources.base import Offer

MINSK = ZoneInfo("Europe/Minsk")
NOW = datetime(2026, 12, 16, 9, 14, tzinfo=MINSK)


def doc():
    return PricesDoc(
        collected_at=NOW,
        sites={"lix": SiteStatus(ok=True, error=None, offers=1),
               "wildberries": SiteStatus(ok=False, error="blocked", offers=0)},
        offers=(
            Offer(slot="bosch-adult/lamb-rice/3", site="lix", shop="Lix", price=Decimal("48.00"), in_stock=True,
                  url="https://lix.by/x/", checked_at=NOW),
            Offer(slot="bosch-adult/lamb-rice/15", site="wildberries", shop="Wildberries", price=None, in_stock=False,
                  url="https://wb/1", checked_at=NOW - timedelta(days=2), note="от, 3 предложения", stale=True),
        ),
    )


def test_dump_and_load_round_trip(tmp_path):
    p = tmp_path / "data" / "prices.json"
    write_json(p, dump_prices(doc()))
    assert load_prices(p) == doc()


def test_prices_are_strings_in_json():
    d = dump_prices(doc())
    assert d["offers"][0]["price"] == "48.00"
    assert d["offers"][1]["price"] is None
    assert d["collected_at"] == "2026-12-16T09:14:00+03:00"
    assert d["sites"]["wildberries"] == {"ok": False, "error": "blocked", "offers": 0}


def test_write_json_is_utf8_and_readable(tmp_path):
    p = tmp_path / "x.json"
    write_json(p, {"shop": "Лепшы сябар"})
    raw = p.read_bytes().decode("utf-8")
    assert "Лепшы сябар" in raw and json.loads(raw) == {"shop": "Лепшы сябар"}
    assert [f.name for f in tmp_path.iterdir()] == ["x.json"]  # без временных файлов


def test_load_missing_file_is_none(tmp_path):
    assert load_prices(tmp_path / "nope.json") is None


def test_card_round_trip_and_absent_when_none(tmp_path):
    o = Offer(slot="s", site="wildberries", shop="Wildberries", price=Decimal("1.00"), in_stock=True,
              url="https://wb/2/other-sellers", checked_at=NOW, card="https://wb/1/detail.aspx")
    d = PricesDoc(collected_at=NOW, sites={}, offers=(o,))
    p = tmp_path / "p.json"
    write_json(p, dump_prices(d))
    assert load_prices(p) == d
    assert "card" not in dump_prices(doc())["offers"][0]
