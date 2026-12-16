from decimal import Decimal

import pytest

from korm.catalog import SourceRef
from korm.sources.base import SourceError
from korm.sources.kormbosch import KormboschFetcher

from .conftest import FIXTURES, NOW

URL = "https://kormbosch.by/catalog/sobaki/korm_sukhoy_dlya_sobak/x/"
ADULT = (FIXTURES / "kormbosch" / "adult_lamb_rice.html").read_text(encoding="utf-8")
LIGHT = (FIXTURES / "kormbosch" / "light_all_out.html").read_text(encoding="utf-8")


def fetch(http_body, option, html=ADULT):
    return KormboschFetcher(http_body(html)).fetch(SourceRef(site="kormbosch", url=URL, option=option), "s", NOW)


@pytest.mark.parametrize("option, price", [
    ("3 кг", "48.00"), ("15 кг", "198.00"), ("15кг х 3 шт", "507.00"), ("15 кг+15кг", "372.00"), ("15 кг+ 3 кг", "240.00"),
])
def test_option_price(http_body, option, price):
    o = fetch(http_body, option)
    assert len(o) == 1 and o[0].price == Decimal(price) and o[0].in_stock
    assert (o[0].shop, o[0].site, o[0].url) == ("kormbosch.by", "kormbosch", URL)


def test_option_spacing_and_case_ignored(http_body):
    assert fetch(http_body, "15 КГ + 15 кг")[0].price == Decimal("372.00")


def test_out_of_stock_option(http_body):
    o = fetch(http_body, "1 кг")[0]
    assert o.in_stock is False and o.price is None


def test_all_out_of_stock(http_body):
    o = fetch(http_body, "12,5 кг", LIGHT)[0]
    assert o.in_stock is False and o.price is None


def test_multipack_with_same_label_is_not_a_single_bag(http_body):
    # на живой странице два варианта «15 кг»: мешок 15 кг и «3кг х 5 шт»;
    # если мешка нет в наличии, пачка из пяти 3-кг не должна выдаваться за мешок 15 кг
    first = ADULT.index('data-name="Bosch Adult с Ягненком и Рисом 15кг"')
    start = ADULT.index('<p class="price">198 руб.</p>', first)
    html = ADULT[:start] + "Нет в наличии" + ADULT[start + len('<p class="price">198 руб.</p>'):]
    o = fetch(http_body, "15 кг", html)[0]
    assert o.in_stock is False and o.price is None


def test_damaged_packaging_is_not_a_bag(http_body):
    html = ADULT.replace('class="amount">3 кг</div>', 'class="amount">15 кг БРАК</div>')
    html = html.replace('<p class="price">198 руб.</p>', '<p class="price">250 руб.</p>')
    assert fetch(http_body, "15 кг", html)[0].price == Decimal("250.00")
    assert fetch(http_body, "15 кг брак", html)[0].price == Decimal("48.00")


def test_unknown_option_is_not_found(http_body):
    with pytest.raises(SourceError) as e:
        fetch(http_body, "7 кг")
    assert e.value.kind == "not_found"


def test_no_options_block_is_changed(http_body):
    with pytest.raises(SourceError) as e:
        fetch(http_body, "15 кг", "<html><h1>Bosch</h1></html>")
    assert e.value.kind == "changed"


SENIOR = (FIXTURES / "kormbosch" / "senior.html").read_text(encoding="utf-8")


def test_senior_pack_of_five_is_not_a_12_5_bag(http_body):
    # на сайте два варианта «12,5 кг»: мешок (нет в наличии) и «5шт по 2,5кг» за 178,90
    o = fetch(http_body, "12,5 кг", SENIOR)[0]
    assert o.in_stock is False and o.price is None


def test_option_can_name_the_variant_by_data_name_tail(http_body):
    o = fetch(http_body, "5шт по 2,5кг", SENIOR)[0]
    assert o.in_stock and o.price == Decimal("178.90")


def test_senior_2_5_bag_not_confused_with_pack_of_2_5(http_body):
    o = fetch(http_body, "2,5 кг", SENIOR)[0]
    assert o.in_stock and o.price == Decimal("38.80")


def test_price_markup_changed_is_changed_not_out_of_stock(http_body):
    html = ADULT.replace('class="price"', 'class="cost"')
    with pytest.raises(SourceError) as e:
        fetch(http_body, "15 кг", html)
    assert e.value.kind == "changed"


SENIOR = (FIXTURES / "kormbosch" / "senior.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("option, html, price", [
    ("3кг х 5 шт", ADULT, "198.00"),        # подписан на сайте «15 кг» — это 5 пачек по 3 кг
    ("5шт по 2,5кг", SENIOR, "178.90"),     # подписан «12,5 кг» — 5 пачек по 2,5 кг
])
def test_multipack_by_data_name(http_body, option, html, price):
    o = fetch(http_body, option, html)[0]
    assert o.in_stock and o.price == Decimal(price)

