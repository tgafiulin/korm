"""Onliner: все магазины по карточке каталога (shop.api.onliner.by, без авторизации)."""
from __future__ import annotations

from datetime import datetime

from korm.catalog import SourceRef
from korm.money import money
from korm.sources.base import Offer, SourceError
from korm.sources.http import Http

POSITIONS = "https://shop.api.onliner.by/products/{key}/positions"
PRODUCT = "https://catalog.onliner.by/sdapi/catalog.api/products/{key}"
PEOPLE_URL = "https://catalog.onliner.by/foodfordog/{maker}/{key}#prices"


class OnlinerFetcher:
    def __init__(self, http: Http):
        self.http = http

    def fetch(self, ref: SourceRef, slot: str, now: datetime) -> list[Offer]:
        try:
            data = self.http.get_json(POSITIONS.format(key=ref.key), params={"town": "all"})
        except SourceError as e:
            if e.kind != "not_found":
                raise
            # у карточки без предложений positions отвечает 404; сама карточка при этом есть
            self.http.get_json(PRODUCT.format(key=ref.key))  # 404 → not_found
            return []

        positions = data.get("positions") if isinstance(data, dict) else None
        primary = positions.get("primary") if isinstance(positions, dict) else None
        shops = data.get("shops") if isinstance(data, dict) else None
        if not isinstance(primary, list) or not isinstance(shops, dict):
            raise SourceError("changed", f"Onliner {ref.key}: нет positions.primary/shops")

        url = PEOPLE_URL.format(maker=ref.maker, key=ref.key)
        offers = []
        for p in primary:
            try:
                shop = shops[str(p["shop_id"])]["title"]
                price = money(p["position_price"]["amount"])
            except (KeyError, TypeError, ValueError) as e:
                raise SourceError("changed", f"Onliner {ref.key}: не разобрать позицию: {e!r}") from e
            term = (p.get("shipping") or {}).get("term") or None
            offers.append(Offer(slot=slot, site="onliner", shop=shop, price=price, in_stock=True,
                                url=url, checked_at=now, note=term))
        return offers
