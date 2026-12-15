"""AMD (amd.by): цена и наличие — из JSON-LD Product на странице товара.

Ловушка (16.12.2026): JSON-LD у AMD невалиден — после числа цены стоит лишний символ
("price":184.12ƃ). Поэтому поля берём регулярным выражением из блока Product, а не json.loads.
"""
from __future__ import annotations

import re
from datetime import datetime

from korm.catalog import SourceRef
from korm.money import money
from korm.sources.base import Offer, SourceError
from korm.sources.http import Http

LD_BLOCK = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S | re.I)
PRODUCT = re.compile(r'"@type"\s*:\s*"Product"')
PRICE = re.compile(r'"price"\s*:\s*"?(\d+(?:[.,]\d+)?)')
AVAIL = re.compile(r'"availability"\s*:\s*"([^"]+)"')


class AmdFetcher:
    def __init__(self, http: Http):
        self.http = http

    def fetch(self, ref: SourceRef, slot: str, now: datetime) -> list[Offer]:
        html = self.http.get_text(ref.url)
        for block in LD_BLOCK.findall(html):
            if not PRODUCT.search(block):
                continue
            price_m, avail_m = PRICE.search(block), AVAIL.search(block)
            if not price_m or not avail_m:
                break
            in_stock = avail_m.group(1).rstrip("/").endswith("InStock")
            return [Offer(slot=slot, site="amd", shop="AMD", price=money(price_m.group(1)), in_stock=in_stock,
                          url=ref.url, checked_at=now)]
        raise SourceError("changed", f"AMD: нет JSON-LD Product с ценой и наличием: {ref.url}")
