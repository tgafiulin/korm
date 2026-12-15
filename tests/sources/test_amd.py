from decimal import Decimal

import pytest

from korm.catalog import SourceRef
from korm.sources.amd import AmdFetcher
from korm.sources.base import SourceError

from .conftest import FIXTURES, NOW

URL = "https://www.amd.by/korma-dlya-sobak/x/"
REF = SourceRef(site="amd", url=URL)


def fetch_amd(http_body, body):
    if not body.startswith("<"):
        body = (FIXTURES / "amd" / body).read_bytes()
    return AmdFetcher(http_body(body)).fetch(REF, "s", NOW)


def test_amd_jsonld_price(http_body):
    o = fetch_amd(http_body, "in_stock.html")
    assert len(o) == 1 and o[0].price == Decimal("184.12") and o[0].in_stock
    assert (o[0].shop, o[0].site, o[0].url) == ("AMD", "amd", URL)


def test_amd_out_of_stock(http_body):
    o = fetch_amd(http_body, "out_of_stock.html")[0]
    assert o.in_stock is False and o.price == Decimal("230.69")


def test_amd_valid_json_ld_also_works(http_body):
    html = ('<script type="application/ld+json">{"@type":"Product","offers":{"@type":"Offer",'
            '"availability":"https://schema.org/InStock","price":"99.5","priceCurrency":"BYN"}}</script>')
    assert fetch_amd(http_body, html)[0].price == Decimal("99.50")


def test_amd_without_jsonld_is_changed(http_body):
    with pytest.raises(SourceError) as e:
        fetch_amd(http_body, "<html><h1>x</h1></html>")
    assert e.value.kind == "changed"
