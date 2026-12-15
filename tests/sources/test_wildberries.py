from decimal import Decimal

import pytest

from korm.catalog import SourceRef
from korm.sources.base import SourceError
from korm.sources.wildberries import WildberriesFetcher, is_check_page, parse_card, parse_others

from .conftest import FIXTURES, NOW


def read(name):
    return (FIXTURES / "wildberries" / name).read_text(encoding="utf-8")


class FakePages:
    def __init__(self, html):
        self.html = html
        self.calls = []

    def page_html(self, url, ready, timeout_s):
        self.calls.append((url, timeout_s, ready(self.html)))
        return self.html


REF = SourceRef(site="wildberries", id=1479184869)


def test_parse_card_price():
    assert parse_card(read("card_adult_15.html")) == (Decimal("227.70"), True)


def test_parse_card_takes_lowest_of_all_sellers():
    html = read("card_renal_2.html")
    assert parse_others(html) == (8, Decimal("74.00"))
    assert parse_card(html) == (Decimal("74.00"), True)


def test_fetch_card():
    pages = FakePages(read("card_adult_15.html"))
    o = WildberriesFetcher(pages).fetch(REF, "s", NOW)
    assert len(o) == 1 and o[0].price == Decimal("227.70") and o[0].in_stock and o[0].note is None
    assert (o[0].shop, o[0].site) == ("Wildberries", "wildberries")
    assert o[0].url == "https://www.wildberries.by/catalog/1479184869/detail.aspx"
    assert pages.calls == [(o[0].url, 20, True)]


def test_fetch_card_with_other_sellers_has_note():
    o = WildberriesFetcher(FakePages(read("card_renal_2.html"))).fetch(REF, "s", NOW)[0]
    assert o.price == Decimal("74.00") and o.note == "от, 8 предложений"


def test_check_page_after_timeout_is_blocked():
    html = read("check_page.html")
    assert is_check_page(html)
    pages = FakePages(html)
    with pytest.raises(SourceError) as e:
        WildberriesFetcher(pages).fetch(REF, "s", NOW)
    assert e.value.kind == "blocked"
    assert pages.calls[0][2] is False  # страница проверки — ещё не готово


def test_sold_out_card():
    html = "<html><h1>Корм</h1><div>Нет в наличии</div></html>"
    assert parse_card(html) == (None, False)
    o = WildberriesFetcher(FakePages(html)).fetch(REF, "s", NOW)[0]
    assert (o.price, o.in_stock) == (None, False)


def test_no_price_is_changed():
    with pytest.raises(SourceError) as e:
        WildberriesFetcher(FakePages("<html><h1>Корм</h1></html>")).fetch(REF, "s", NOW)
    assert e.value.kind == "changed"
