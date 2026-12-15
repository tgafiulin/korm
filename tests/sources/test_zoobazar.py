import json
from decimal import Decimal

import httpx
import pytest

from korm.catalog import SourceRef
from korm.sources.base import SourceError
from korm.sources.http import Http
from korm.sources.zoobazar import ZoobazarFetcher

from .conftest import FIXTURES, NOW

URL = ("https://zoobazar.by/catalog/sobaki/sukhie_korma/super_premium_klassa_5/"
       "korm_bosch_dlya_vzroslykh_sobak_s_yagnenkom_i_risom_adult_lamb_rice_15_kg/")
QUERY = "Корм Bosch для взрослых собак, с ягненком и рисом"
REF = SourceRef(site="zoobazar", url=URL, query=QUERY)


def fetcher(body: str, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(request)
        return httpx.Response(200, text=body)
    return ZoobazarFetcher(Http(httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda s: None))


def fixture(name):
    return (FIXTURES / "zoobazar" / name).read_text(encoding="utf-8")


def test_price_from_search():
    seen = []
    o = fetcher(fixture("search_adult_lamb_rice.json"), seen).fetch(REF, "s", NOW)
    assert len(o) == 1 and o[0].price == Decimal("231.22") and o[0].in_stock
    assert (o[0].shop, o[0].site, o[0].url) == ("Zoobazar", "zoobazar", URL)
    q = seen[0].url
    assert q.path == "/local/ajax/search.php"
    assert dict(q.params) == {"id": "11571", "query": QUERY, "limit": "20", "categories": "0", "fields": "true"}


def test_not_in_presence():
    j = json.loads(fixture("search_adult_lamb_rice.json"))
    for it in j["results"]["items"]:
        it["is_presence"] = False
    o = fetcher(json.dumps(j)).fetch(REF, "s", NOW)[0]
    assert o.in_stock is False and o.price == Decimal("231.22")


def test_other_url_is_not_found():
    ref = SourceRef(site="zoobazar", url="https://zoobazar.by/catalog/other/", query=QUERY)
    with pytest.raises(SourceError) as e:
        fetcher(fixture("search_adult_lamb_rice.json")).fetch(ref, "s", NOW)
    assert e.value.kind == "not_found"


def test_empty_search_is_not_found():
    with pytest.raises(SourceError) as e:
        fetcher(fixture("search_empty.json")).fetch(REF, "s", NOW)
    assert e.value.kind == "not_found"


@pytest.mark.parametrize("body", ['{"results": {}}', '[]', '{"results": {"items": [{"url": "%s", "price": "1", "is_presence": "Y"}]}}'])
def test_strange_answer_is_changed(body):
    body = body.replace("%s", URL.removeprefix("https://zoobazar.by"))
    with pytest.raises(SourceError) as e:
        fetcher(body).fetch(REF, "s", NOW)
    assert e.value.kind == "changed"
