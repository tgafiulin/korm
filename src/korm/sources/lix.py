"""Lix (lix.by): цена со страницы товара — [itemprop=price]@content."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from bs4 import BeautifulSoup

from korm.catalog import SourceRef
from korm.money import money
from korm.sources.base import Offer, SourceError
from korm.sources.http import Http

OUT_OF_STOCK = "Нет в наличии"


class LixFetcher:
    def __init__(self, http: Http):
        self.http = http

    def fetch(self, ref: SourceRef, slot: str, now: datetime) -> list[Offer]:
        html = self.http.get_text(ref.url)
        soup = BeautifulSoup(html, "html.parser")
        tag = soup.select_one("[itemprop=price]")
        price = None
        if tag is not None and tag.get("content"):
            try:
                price = money(tag["content"])
            except ValueError as e:
                raise SourceError("changed", f"Lix: цена не число: {tag['content']!r}") from e
        if price is not None and price > Decimal(0):
            return [self._offer(ref, slot, now, price, True)]
        if OUT_OF_STOCK in soup.get_text(" "):
            return [self._offer(ref, slot, now, None, False)]
        raise SourceError("changed", f"Lix: нет ни цены, ни «{OUT_OF_STOCK}»: {ref.url}")

    @staticmethod
    def _offer(ref, slot, now, price, in_stock):
        return Offer(slot=slot, site="lix", shop="Lix", price=price, in_stock=in_stock, url=ref.url, checked_at=now)
