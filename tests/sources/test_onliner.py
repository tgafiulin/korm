import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from korm.catalog import SourceRef
from korm.sources.base import SourceError
from korm.sources.http import Http
from korm.sources.onliner import OnlinerFetcher

FIX = Path(__file__).parent.parent / "fixtures" / "onliner"
NOW = datetime(2026, 12, 16, 9, 0, tzinfo=ZoneInfo("Europe/Minsk"))
REF = SourceRef(site="onliner", key="adult_lambrice15")
SLOT = "bosch-adult/lamb-rice/15"


def fetcher(routes: dict[str, tuple[int, str]]):
    """routes: начало пути → (код, тело)."""
    def handler(request):
        for prefix, (status, body) in routes.items():
            if request.url.path.startswith(prefix):
                return httpx.Response(status, text=body)
        return httpx.Response(500, text="нет маршрута")
    return OnlinerFetcher(Http(httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda s: None))


def text(name):
    return (FIX / name).read_text(encoding="utf-8")


def test_offers_from_positions():
    offers = fetcher({"/products/adult_lambrice15/positions": (200, text("positions_adult_lambrice15.json"))}).fetch(REF, SLOT, NOW)
    assert {o.shop for o in offers} >= {"Лепшы сябар"}
    assert all(o.url == "https://catalog.onliner.by/foodfordog/boschpet/adult_lambrice15#prices" for o in offers)
    assert all(isinstance(o.price, Decimal) for o in offers)
    lepshy = next(o for o in offers if o.shop == "Лепшы сябар")
    assert lepshy.price == Decimal("196.00") and lepshy.in_stock and lepshy.slot == SLOT
    assert lepshy.site == "onliner" and lepshy.checked_at == NOW and lepshy.note == "послезавтра"
    no_term = next(o for o in offers if o.shop == "Профсотрудничество")
    assert no_term.note is None


def test_royal_canin_maker_in_url():
    ref = SourceRef(site="onliner", key="adult_lambrice15", maker="royalcanin")
    offers = fetcher({"/products/": (200, text("positions_adult_lambrice15.json"))}).fetch(ref, SLOT, NOW)
    assert offers[0].url == "https://catalog.onliner.by/foodfordog/royalcanin/adult_lambrice15#prices"


def test_empty_primary_gives_no_offers():
    j = json.loads(text("positions_adult_lambrice15.json"))
    j["positions"]["primary"] = []
    assert fetcher({"/products/": (200, json.dumps(j))}).fetch(REF, SLOT, NOW) == []


def test_card_without_offers_404_positions_gives_no_offers():
    # живое поведение: у карточки без предложений positions → 404, а сама карточка в каталоге есть
    ref = SourceRef(site="onliner", key="adult_lambrice1")
    f = fetcher({
        "/products/adult_lambrice1/positions": (404, text("positions_404.json")),
        "/sdapi/catalog.api/products/adult_lambrice1": (200, text("product_adult_lambrice1.json")),
    })
    assert f.fetch(ref, "bosch-adult/lamb-rice/1", NOW) == []


def test_unknown_key_is_not_found():
    ref = SourceRef(site="onliner", key="no_such_key")
    f = fetcher({
        "/products/no_such_key/positions": (404, text("positions_404.json")),
        "/sdapi/catalog.api/products/no_such_key": (404, text("positions_404.json")),
    })
    with pytest.raises(SourceError) as e:
        f.fetch(ref, SLOT, NOW)
    assert e.value.kind == "not_found"


def test_missing_positions_is_changed():
    with pytest.raises(SourceError) as e:
        fetcher({"/products/": (200, '{"shops": {}}')}).fetch(REF, SLOT, NOW)
    assert e.value.kind == "changed"


def test_unknown_shop_or_bad_price_is_changed():
    j = json.loads(text("positions_adult_lambrice15.json"))
    j["positions"]["primary"][0]["position_price"] = {"amount": None}
    with pytest.raises(SourceError) as e:
        fetcher({"/products/": (200, json.dumps(j))}).fetch(REF, SLOT, NOW)
    assert e.value.kind == "changed"
