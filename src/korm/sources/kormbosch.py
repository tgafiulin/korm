"""kormbosch.by (импортёр Bosch): одна страница на товар, варианты веса и наборы внутри.

Блок «Опции товара»: div.offer[data-offers-select-price] с подписью .amount и p.price
(или «Нет в наличии»). Вариант выбирается по option из каталога (без пробелов и регистра): это подпись варианта
или конец его data-name (например «5шт по 2,5кг» — пачка, подписанная на сайте «12,5 кг»).

Ловушка: подпись может повторяться. На странице Adult Lamb & Rice два варианта «15 кг» —
мешок 15 кг и «3кг х 5 шт» (видно по data-name). Пачка из нескольких мешков (в подписи или
data-name есть «шт» или «+») и повреждённая упаковка («брак») подходят только опции,
где эти слова есть, — иначе под видом мешка показали бы другую фасовку.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from bs4 import BeautifulSoup

from korm.catalog import SourceRef
from korm.money import money
from korm.sources.base import Offer, SourceError
from korm.sources.http import Http

SHOP = "kormbosch.by (импортёр)"
PRICE = re.compile(r"(\d[\d\s]*(?:[.,]\d+)?)\s*руб")
MARKERS = ("шт", "+", "брак")


@dataclass(frozen=True)
class Variant:
    label: str
    name: str
    price: Decimal | None
    in_stock: bool


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s).lower()


def parse_options(html: str) -> list[Variant]:
    soup = BeautifulSoup(html, "html.parser")
    block = soup.select_one(".product-info__options")
    if block is None:
        raise SourceError("changed", "kormbosch: нет блока «Опции товара»")
    variants = []
    for div in block.select("[data-offers-select-price]"):
        amount = div.select_one(".amount")
        if amount is None:
            raise SourceError("changed", "kormbosch: у варианта нет подписи .amount")
        p = div.select_one(".price")
        price = None
        if p is None and "нет в наличии" not in div.get_text(" ").lower():
            raise SourceError("changed", f"kormbosch: у варианта «{amount.get_text(' ', strip=True)}» нет ни цены, ни «Нет в наличии»")
        if p is not None:
            m = PRICE.search(p.get_text(" "))
            if not m:
                raise SourceError("changed", f"kormbosch: цена не разобрана: {p.get_text(' ', strip=True)!r}")
            price = money(re.sub(r"\s", "", m.group(1)))
        variants.append(Variant(label=amount.get_text(" ", strip=True), name=div.get("data-name", ""),
                                price=price, in_stock=price is not None))
    if not variants:
        raise SourceError("changed", "kormbosch: в блоке «Опции товара» нет вариантов")
    return variants


def _markers(*texts: str) -> set[str]:
    joined = " ".join(norm(t) for t in texts)
    return {m for m in MARKERS if m in joined}


def _match(v: Variant, option: str) -> bool:
    # опция — подпись варианта («15 кг») или конец его data-name («5шт по 2,5кг»)
    if norm(v.label) != norm(option) and not norm(v.name).endswith(norm(option)):
        return False
    # пачка/брак подходят только опции, которая сама их называет
    return _markers(v.label, v.name) <= _markers(option)


class KormboschFetcher:
    def __init__(self, http: Http):
        self.http = http

    def fetch(self, ref: SourceRef, slot: str, now: datetime) -> list[Offer]:
        variants = parse_options(self.http.get_text(ref.url))
        matched = [v for v in variants if _match(v, ref.option)]
        if not matched:
            raise SourceError("not_found", f"kormbosch: нет варианта «{ref.option}»: {ref.url}")
        in_stock = [v for v in matched if v.in_stock]
        price = min(v.price for v in in_stock) if in_stock else None
        return [Offer(slot=slot, site="kormbosch", shop=SHOP, price=price, in_stock=bool(in_stock),
                      url=ref.url, checked_at=now)]
