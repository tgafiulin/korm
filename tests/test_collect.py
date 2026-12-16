from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from korm.catalog import load_catalog
from korm.collect import collect
from korm.prices import PricesDoc, SiteStatus
from korm.sources.base import Offer, SourceError

MINSK = ZoneInfo("Europe/Minsk")
NOW = datetime(2026, 12, 16, 9, 0, tzinfo=MINSK)
YESTERDAY = NOW - timedelta(days=1)
CAT = load_catalog(Path(__file__).parent / "fixtures" / "catalog_small.toml")
S3 = "bosch-adult/lamb-rice/3"
LIX_URL = "https://lix.by/catalog/korma-dlja-sobak/bosch-adult-lamb-rice-yagnenok-s-risom-3-kg/"


class Fixed:
    """Фетчер, отдающий по одному предложению на карточку."""
    def __init__(self, price="10.00"):
        self.price = price
        self.calls = []

    def fetch(self, ref, slot, now):
        self.calls.append((ref, slot))
        url = ref.url or f"https://x/{ref.key or ref.id}"
        return [Offer(slot=slot, site=ref.site, shop=ref.site.title(), price=Decimal(self.price), in_stock=True,
                      url=url, checked_at=now)]


class Raising:
    def __init__(self, kind):
        self.kind = kind

    def fetch(self, ref, slot, now):
        raise SourceError(self.kind, "тест")


class Boom:
    def fetch(self, ref, slot, now):
        raise RuntimeError("неожиданно")


def doc_with(*offers):
    return PricesDoc(collected_at=YESTERDAY, sites={}, offers=tuple(offers))


def all_fetchers():
    return {s: Fixed() for s in ("onliner", "lix", "kormbosch", "wildberries", "ozon")}


def test_collects_all_slots_with_fake_fetchers():
    f = all_fetchers()
    doc = collect(CAT, f, None, NOW)
    assert doc.collected_at == NOW
    assert [(o.slot, o.site) for o in doc.offers] == [
        (S3, "onliner"), (S3, "lix"),
        ("bosch-adult/lamb-rice/15", "onliner"), ("bosch-adult/lamb-rice/15", "wildberries"),
        ("bosch-adult/lamb-rice/3 × 15 кг", "kormbosch"),
    ]
    assert doc.sites["onliner"] == SiteStatus(ok=True, error=None, offers=2)
    assert doc.sites["kormbosch"] == SiteStatus(ok=True, error=None, offers=1)


def test_failed_site_keeps_previous_offers_as_stale():
    prev = doc_with(
        Offer(slot=S3, site="lix", shop="Lix", price=Decimal("48.00"), in_stock=True, url=LIX_URL, checked_at=YESTERDAY),
        Offer(slot=S3, site="lix", shop="Lix", price=Decimal("1.00"), in_stock=True, url="https://lix.by/old-card/",
              checked_at=YESTERDAY),  # карточка, которой больше нет в каталоге, — не переносится
    )
    f = all_fetchers()
    f["lix"] = Raising("blocked")
    doc = collect(CAT, f, prev, NOW)
    lix = [o for o in doc.offers if o.site == "lix"]
    assert len(lix) == 1
    assert lix[0].stale and lix[0].checked_at == YESTERDAY and lix[0].price == Decimal("48.00")
    assert doc.sites["lix"] == SiteStatus(ok=False, error="blocked", offers=0)


def test_failed_onliner_keeps_offers_by_people_url():
    url = "https://catalog.onliner.by/foodfordog/boschpet/adult_lambrice3#prices"
    prev = doc_with(*[Offer(slot=S3, site="onliner", shop=s, price=Decimal("47.90"), in_stock=True, url=url,
                            checked_at=YESTERDAY) for s in ("Golden", "21vek")])
    f = all_fetchers()
    f["onliner"] = Raising("network")
    doc = collect(CAT, f, prev, NOW)
    onl = [o for o in doc.offers if o.site == "onliner"]
    assert {o.shop for o in onl} == {"Golden", "21vek"} and all(o.stale for o in onl)
    assert doc.sites["onliner"].error == "network"


def test_unexpected_exception_is_changed_and_others_continue():
    f = all_fetchers()
    f["onliner"] = Boom()
    doc = collect(CAT, f, None, NOW)
    assert doc.sites["onliner"] == SiteStatus(ok=False, error="changed", offers=0)
    assert any(o.site == "lix" for o in doc.offers)
    assert doc.sites["wildberries"].ok


def test_first_error_of_site_is_kept():
    class Mixed:
        def __init__(self):
            self.n = 0
        def fetch(self, ref, slot, now):
            self.n += 1
            raise SourceError("not_found" if self.n == 1 else "blocked")
    f = all_fetchers()
    f["onliner"] = Mixed()
    assert collect(CAT, f, None, NOW).sites["onliner"].error == "not_found"


def test_ozon_sources_are_not_fetched():
    f = all_fetchers()
    collect(CAT, f, None, NOW)
    assert f["ozon"].calls == []
    assert "ozon" not in collect(CAT, f, None, NOW).sites


def test_sites_without_fetcher_are_skipped():
    doc = collect(CAT, {"lix": Fixed()}, None, NOW)
    assert set(doc.sites) == {"lix"} and [o.site for o in doc.offers] == ["lix"]


def test_errors_are_logged_with_card(caplog):
    import logging
    f = all_fetchers()
    f["lix"] = Raising("blocked")
    f["onliner"] = Boom()
    with caplog.at_level(logging.WARNING, logger="korm.test"):
        collect(CAT, f, None, NOW, log=logging.getLogger("korm.test"))
    text = caplog.text
    assert "lix" in text and S3 in text and "blocked" in text
    assert "onliner" in text and "неожиданно" in text


def _o(shop, price, slot=S3, in_stock=True, note=None):
    return Offer(slot=slot, site="x", shop=shop, price=Decimal(price) if price else None, in_stock=in_stock,
                 url=f"https://x/{shop}", checked_at=NOW, note=note)


def test_suspicious_low_price_is_reported():
    from korm.collect import suspicious_prices
    doc = PricesDoc(collected_at=NOW, sites={}, offers=(
        _o("A", "48.00"), _o("B", "47.90"), _o("C", "49.48"),
        _o("Wildberries", "38.44", note="от, 5 предложений"),
    ))
    lines = suspicious_prices(doc)
    assert len(lines) == 1
    assert "Wildberries" in lines[0] and "38.44" in lines[0] and S3 in lines[0]
    assert "48.00" in lines[0] and "https://x/Wildberries" in lines[0] and "от, 5 предложений" in lines[0]


def test_normal_spread_and_thin_slots_are_not_suspicious():
    from korm.collect import suspicious_prices
    doc = PricesDoc(collected_at=NOW, sites={}, offers=(
        _o("A", "48.00"), _o("B", "47.90"), _o("C", "42.00"),          # 42 ≥ 85% от 47.95
        _o("Solo", "10.00", slot="s2"), _o("Other", "50.00", slot="s2"),  # меньше двух других — не судим
        _o("Gone", None, in_stock=False), _o("Old", "1.00", in_stock=False),
    ))
    assert suspicious_prices(doc) == []


def test_failed_site_keeps_offer_whose_url_differs_from_card():
    # Wildberries ссылается на страницу продавцов самого дешёвого артикула; переносим по card
    card = "https://www.wildberries.by/catalog/1479184869/detail.aspx"
    prev = doc_with(Offer(slot="bosch-adult/lamb-rice/15", site="wildberries", shop="Wildberries",
                          price=Decimal("200.00"), in_stock=True, url="https://www.wildberries.by/catalog/1/other-sellers",
                          checked_at=YESTERDAY, card=card))
    f = all_fetchers()
    f["wildberries"] = Raising("blocked")
    wb = [o for o in collect(CAT, f, prev, NOW).offers if o.site == "wildberries"]
    assert len(wb) == 1 and wb[0].stale and wb[0].card == card
