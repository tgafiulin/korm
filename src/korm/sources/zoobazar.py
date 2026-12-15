"""Zoobazar (zoobazar.by): цена из поискового API сайта, элемент с нужным url.

Пустая выдача приходит как {"query": "", "history": []} — без results: это «не найдено».
"""
from __future__ import annotations

from datetime import datetime

from korm.catalog import SourceRef
from korm.money import money
from korm.sources.base import Offer, SourceError
from korm.sources.http import Http

SEARCH = "https://zoobazar.by/local/ajax/search.php"
BASE = "https://zoobazar.by"


class ZoobazarFetcher:
    def __init__(self, http: Http):
        self.http = http

    def fetch(self, ref: SourceRef, slot: str, now: datetime) -> list[Offer]:
        data = self.http.get_json(SEARCH, params={"id": "11571", "query": ref.query, "limit": "20",
                                                  "categories": "0", "fields": "true"})
        if not isinstance(data, dict):
            raise SourceError("changed", "Zoobazar: ответ поиска не объект")
        if "results" not in data and "query" in data:
            items = []  # пустая выдача
        else:
            results = data.get("results")
            items = results.get("items") if isinstance(results, dict) else None
            if not isinstance(items, list):
                raise SourceError("changed", "Zoobazar: нет results.items")
        for it in items:
            if not isinstance(it, dict) or BASE + str(it.get("url", "")) != ref.url:
                continue
            if not isinstance(it.get("is_presence"), bool):
                raise SourceError("changed", f"Zoobazar: is_presence не bool: {it.get('is_presence')!r}")
            try:
                price = money(it["price"])
            except (KeyError, TypeError, ValueError) as e:
                raise SourceError("changed", f"Zoobazar: цена не разобрана: {it.get('price')!r}") from e
            return [Offer(slot=slot, site="zoobazar", shop="Zoobazar", price=price, in_stock=it["is_presence"],
                          url=ref.url, checked_at=now)]
        raise SourceError("not_found", f"Zoobazar: по запросу «{ref.query}» нет {ref.url}")
