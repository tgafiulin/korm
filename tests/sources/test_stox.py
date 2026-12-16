from decimal import Decimal

import pytest

from korm.catalog import SourceRef
from korm.sources.base import SourceError
from korm.sources.stox import StoxFetcher

from .conftest import FIXTURES, NOW

URL = "https://stox.by/product/suhoj-korm-dla-sobak-bosch-sensitive-lamb-rice-3-kg-sensitiv-agnenok-s-risom"
REF = SourceRef(site="stox", url=URL)


def ld(offer: str) -> str:
    return ('<html><script type="application/ld+json">{"@context":"https://schema.org","@type":"Product",'
            '"name":"x","offers":' + offer + '}</script></html>')


def fetch(http_body, body):
    if not body.startswith("<"):
        body = (FIXTURES / "stox" / body).read_bytes()
    return StoxFetcher(http_body(body)).fetch(REF, "s", NOW)


def test_stox_in_stock_price_from_json_ld(http_body):
    o = fetch(http_body, "in_stock.html")
    assert len(o) == 1
    assert o[0].price == Decimal("70.74") and o[0].in_stock
    assert (o[0].shop, o[0].site, o[0].url) == ("stox.by", "stox", URL)


def test_stox_out_of_stock(http_body):
    o = fetch(http_body, ld('{"@type":"Offer","price":70.74,"priceCurrency":"BYN",'
                            '"availability":"https://schema.org/OutOfStock"}'))[0]
    assert (o.price, o.in_stock) == (None, False)


def test_stox_preorder_is_not_in_stock(http_body):
    o = fetch(http_body, ld('{"@type":"Offer","price":70.74,"priceCurrency":"BYN",'
                            '"availability":"https://schema.org/PreOrder"}'))[0]
    assert (o.price, o.in_stock) == (None, False)


def test_stox_price_is_decimal_rounded(http_body):
    o = fetch(http_body, ld('{"@type":"Offer","price":252.5,"priceCurrency":"BYN",'
                            '"availability":"https://schema.org/InStock"}'))[0]
    assert o.price == Decimal("252.50")


@pytest.mark.parametrize("body", [
    "<html><h1>x</h1></html>",
    ld('{"@type":"Offer","price":70.74,"priceCurrency":"RUB","availability":"https://schema.org/InStock"}'),
    ld('{"@type":"Offer","price":0,"priceCurrency":"BYN","availability":"https://schema.org/InStock"}'),
    ld('{"@type":"Offer","price":70.74,"priceCurrency":"BYN"}'),
])
def test_stox_unexpected_page_is_changed(http_body, body):
    with pytest.raises(SourceError) as e:
        fetch(http_body, body)
    assert e.value.kind == "changed"
