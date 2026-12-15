"""Сбор: обойти все карточки каталога, собрать предложения, ошибки площадок не теряют прошлые цены."""
from __future__ import annotations

import logging
from dataclasses import replace
from datetime import datetime
from typing import Mapping

from korm.catalog import Catalog, iter_slots, people_url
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
                              if o.slot == slot and o.site == ref.site and o.url == url)
                continue
            offers.extend(got)
            count[ref.site] += len(got)

    sites = {s: SiteStatus(ok=ok[s], error=error[s], offers=count[s]) for s in ok}
    return PricesDoc(collected_at=now, sites=sites, offers=tuple(offers))
