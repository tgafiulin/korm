"""stox.by: цена и наличие со страницы товара — разметка schema.org Product (JSON-LD), offers."""
from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal

from bs4 import BeautifulSoup

from korm.catalog import SourceRef
from korm.money import money
from korm.sources.base import Offer, SourceError
from korm.sources.http import Http

IN_STOCK = "https://schema.org/InStock"
# «Нет в наличии» и «Под заказ» — не в наличии: цены нет
NOT_IN_STOCK = {"https://schema.org/OutOfStock", "https://schema.org/PreOrder",
                "https://schema.org/BackOrder", "https://schema.org/SoldOut",
                "https://schema.org/Discontinued"}


class StoxFetcher:
    def __init__(self, http: Http):
        self.http = http

    def fetch(self, ref: SourceRef, slot: str, now: datetime) -> list[Offer]:
        offer = _product_offer(self.http.get_text(ref.url), ref.url)
        availability = offer.get("availability")
        if availability in NOT_IN_STOCK:
            return [self._offer(ref, slot, now, None, False)]
        if availability != IN_STOCK:
            raise SourceError("changed", f"stox.by: непонятное наличие {availability!r}: {ref.url}")
        if offer.get("priceCurrency") != "BYN":
            raise SourceError("changed", f"stox.by: валюта {offer.get('priceCurrency')!r}: {ref.url}")
        try:
            price = money(str(offer.get("price")))
        except ValueError as e:
            raise SourceError("changed", f"stox.by: цена не число: {offer.get('price')!r}") from e
        if price <= Decimal(0):
            raise SourceError("changed", f"stox.by: цена {price} при «в наличии»: {ref.url}")
        return [self._offer(ref, slot, now, price, True)]

    @staticmethod
    def _offer(ref, slot, now, price, in_stock):
        return Offer(slot=slot, site="stox", shop="stox.by", price=price, in_stock=in_stock, url=ref.url,
                     checked_at=now)


def _product_offer(html: str, url: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.string or "", parse_float=Decimal)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "Product":
            offer = data.get("offers")
            if isinstance(offer, list) and offer:
                offer = offer[0]
            if isinstance(offer, dict):
                return offer
    raise SourceError("changed", f"stox.by: нет разметки товара (Product/offers): {url}")
