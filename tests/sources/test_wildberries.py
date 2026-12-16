from decimal import Decimal

import pytest

from korm.catalog import SourceRef
from korm.sources.base import SourceError
from korm.sources.wildberries import WildberriesFetcher, is_check_page, parse_sellers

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


REF = SourceRef(site="wildberries", id=212001997)


def test_parse_sellers_lists_main_card_and_other_sellers():
    sellers = parse_sellers(read("other_sellers_adult_3.html"))
    assert sellers[0] == (212001997, Decimal("51.87"))
    assert (2374100298, Decimal("38.44")) in sellers
    assert len(sellers) == 6


def test_parse_sellers_without_others():
    assert parse_sellers(read("other_sellers_none.html")) == [(1479184869, Decimal("227.70"))]


def test_fetch_takes_lowest_and_links_to_its_other_sellers_page():
    pages = FakePages(read("other_sellers_adult_3.html"))
    o = WildberriesFetcher(pages).fetch(REF, "s", NOW)
    assert len(o) == 1
    assert o[0].price == Decimal("38.44") and o[0].in_stock
    assert o[0].url == "https://www.wildberries.by/catalog/2374100298/other-sellers"
    assert o[0].card == "https://www.wildberries.by/catalog/212001997/detail.aspx"
    assert o[0].note == "от, 6 предложений"
    assert (o[0].shop, o[0].site) == ("Wildberries", "wildberries")
    assert pages.calls == [("https://www.wildberries.by/catalog/212001997/other-sellers", 20, True)]


def test_fetch_single_seller():
    ref = SourceRef(site="wildberries", id=1479184869)
    o = WildberriesFetcher(FakePages(read("other_sellers_none.html"))).fetch(ref, "s", NOW)[0]
    assert o.price == Decimal("227.70") and o.note is None
    assert o.url == "https://www.wildberries.by/catalog/1479184869/other-sellers"


def test_check_page_after_timeout_is_blocked():
    html = read("check_page.html")
    assert is_check_page(html)
    pages = FakePages(html)
    with pytest.raises(SourceError) as e:
        WildberriesFetcher(pages).fetch(REF, "s", NOW)
    assert e.value.kind == "blocked"
    assert pages.calls[0][2] is False


def test_sold_out_card():
    html = "<html><h1>Корм</h1><div>Нет в наличии</div></html>"
    o = WildberriesFetcher(FakePages(html)).fetch(REF, "s", NOW)[0]
    assert (o.price, o.in_stock) == (None, False)
    assert o.url == "https://www.wildberries.by/catalog/212001997/other-sellers"


def test_no_price_is_changed():
    with pytest.raises(SourceError) as e:
        WildberriesFetcher(FakePages("<html><h1>Корм</h1></html>")).fetch(REF, "s", NOW)
    assert e.value.kind == "changed"
