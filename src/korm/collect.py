"""Сбор: обойти все карточки каталога, собрать предложения, ошибки площадок не теряют прошлые цены."""
from __future__ import annotations

import logging
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from typing import Mapping

from korm.catalog import Catalog, iter_slots, people_url
from korm.money import money_str
from korm.prices import PricesDoc, SiteStatus
from korm.sources.base import Fetcher, Offer, SourceError

MANUAL_SITES = {"ozon"}  # цены даёт только закладка


def collect(catalog: Catalog, fetchers: Mapping[str, Fetcher], previous: PricesDoc | None,
            now: datetime, log: logging.Logger | None = None) -> PricesDoc:
    prev = previous.offers if previous else ()
    offers: list[Offer] = []
    ok: dict[str, bool] = {}
    error: dict[str, str | None] = {}
    count: dict[str, int] = {}

    for slot, _line, _flavor, weight in iter_slots(catalog):
        for ref in weight.sources:
            if ref.site in MANUAL_SITES or ref.site not in fetchers:
                continue
            ok.setdefault(ref.site, True)
            error.setdefault(ref.site, None)
            count.setdefault(ref.site, 0)
            try:
                got = fetchers[ref.site].fetch(ref, slot, now)
            except Exception as e:  # noqa: BLE001 — сбор не прерывается ни из-за какой площадки
                kind = e.kind if isinstance(e, SourceError) else "changed"
                if log:
                    log.warning("%s: %s — %s: %s", ref.site, slot, kind, e if isinstance(e, SourceError) else repr(e))
                if ok[ref.site]:
                    ok[ref.site], error[ref.site] = False, kind
                url = people_url(ref)
                offers.extend(replace(o, stale=True) for o in prev
                              if o.slot == slot and o.site == ref.site and (o.card or o.url) == url)
                continue
            offers.extend(got)
            count[ref.site] += len(got)

    sites = {s: SiteStatus(ok=ok[s], error=error[s], offers=count[s]) for s in ok}
    return PricesDoc(collected_at=now, sites=sites, offers=tuple(offers))


SUSPICIOUS_RATIO = Decimal("0.85")


def suspicious_prices(doc: PricesDoc, ratio: Decimal = SUSPICIOUS_RATIO) -> list[str]:
    """Строки для журнала: цены в наличии ниже ratio × медианы остальных предложений того же веса.

    Ничего не прячет — только просит владельца проверить глазами (например, «Все N предложений от X»
    на Wildberries может оказаться другим товаром).
    """
    by_slot: dict[str, list[Offer]] = {}
    for o in doc.offers:
        if o.in_stock and o.price is not None:
            by_slot.setdefault(o.slot, []).append(o)
    lines = []
    for slot, offers in by_slot.items():
        for o in offers:
            others = sorted(x.price for x in offers if x is not o)
            if len(others) < 2:
                continue
            mid = len(others) // 2
            median = others[mid] if len(others) % 2 else (others[mid - 1] + others[mid]) / 2
            if o.price < median * ratio:
                note = f", {o.note}" if o.note else ""
                lines.append(f"подозрительно низкая цена: {slot} — {o.shop} {money_str(o.price)} BYN{note} "
                             f"(у остальных обычно {money_str(median)}), проверьте: {o.url}")
    return lines
