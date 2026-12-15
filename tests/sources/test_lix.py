from decimal import Decimal

import pytest

from korm.catalog import SourceRef
from korm.sources.base import SourceError
from korm.sources.lix import LixFetcher

from .conftest import FIXTURES, NOW

URL = "https://lix.by/catalog/korma-dlja-sobak/x/"
REF = SourceRef(site="lix", url=URL)


def fetch(http_body, body):
    if not body.startswith("<"):
        body = (FIXTURES / "lix" / body).read_bytes()
    return LixFetcher(http_body(body)).fetch(REF, "s", NOW)


def test_lix_in_stock_price(http_body):
    o = fetch(http_body, "in_stock.html")
    assert len(o) == 1
    assert o[0].price == Decimal("256.20") and o[0].in_stock
    assert (o[0].shop, o[0].site, o[0].url) == ("Lix", "lix", URL)


def test_lix_out_of_stock(http_body):
    o = fetch(http_body, "out_of_stock.html")[0]
    assert (o.price, o.in_stock) == (None, False)


def test_lix_no_price_block_is_changed(http_body):
    with pytest.raises(SourceError) as e:
        fetch(http_body, "<html><h1>x</h1></html>")
    assert e.value.kind == "changed"


def test_lix_zero_price_without_out_of_stock_text_is_changed(http_body):
    with pytest.raises(SourceError) as e:
        fetch(http_body, '<html><meta itemprop="price" content="0"></html>')
    assert e.value.kind == "changed"
