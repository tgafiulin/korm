"""data/prices.json: что собрано, когда, какие площадки ответили."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from korm.money import money, money_str
from korm.sources.base import Offer


@dataclass(frozen=True)
class SiteStatus:
    ok: bool
    error: str | None
    offers: int


@dataclass(frozen=True)
class PricesDoc:
    collected_at: datetime
    sites: dict[str, SiteStatus]
    offers: tuple[Offer, ...]


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def dump_prices(doc: PricesDoc) -> dict:
    return {
        "collected_at": _iso(doc.collected_at),
        "sites": {name: {"ok": s.ok, "error": s.error, "offers": s.offers} for name, s in sorted(doc.sites.items())},
        "offers": [
            {
                "slot": o.slot,
                "site": o.site,
                "shop": o.shop,
                "price": money_str(o.price) if o.price is not None else None,
                "in_stock": o.in_stock,
                "url": o.url,
                "checked_at": _iso(o.checked_at),
                "note": o.note,
                "stale": o.stale,
                **({"card": o.card} if o.card else {}),
            }
            for o in doc.offers
        ],
    }


def _offer(d: dict) -> Offer:
    return Offer(
        slot=d["slot"], site=d["site"], shop=d["shop"],
        price=money(d["price"]) if d.get("price") is not None else None,
        in_stock=bool(d["in_stock"]), url=d["url"],
        checked_at=datetime.fromisoformat(d["checked_at"]),
        note=d.get("note"), stale=bool(d.get("stale", False)), card=d.get("card"),
    )


def load_prices(path: Path) -> PricesDoc | None:
    path = Path(path)
    if not path.exists():
        return None
    d = json.loads(path.read_text(encoding="utf-8"))
    return PricesDoc(
        collected_at=datetime.fromisoformat(d["collected_at"]),
        sites={k: SiteStatus(ok=v["ok"], error=v.get("error"), offers=v.get("offers", 0)) for k, v in d["sites"].items()},
        offers=tuple(_offer(o) for o in d["offers"]),
    )


def write_json(path: Path, data: dict) -> None:
    """Атомарно: временный файл рядом + os.replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
