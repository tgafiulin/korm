"""Общие типы площадок: предложение, ошибка площадки, протокол фетчера."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal, Protocol

from korm.catalog import SourceRef

Kind = Literal["blocked", "not_found", "changed", "network"]
KINDS = ("blocked", "not_found", "changed", "network")


@dataclass(frozen=True)
class Offer:
    slot: str
    site: str
    shop: str
    price: Decimal | None
    in_stock: bool
    url: str
    checked_at: datetime
    note: str | None = None
    stale: bool = False
    card: str | None = None  # карточка из каталога, если url предложения ведёт в другое место


class SourceError(Exception):
    """Площадка не дала цену. kind: blocked | not_found | changed | network."""

    def __init__(self, kind: Kind, detail: str = ""):
        if kind not in KINDS:
            raise ValueError(f"неизвестный вид ошибки площадки: {kind}")
        self.kind = kind
        self.detail = detail
        super().__init__(f"{kind}: {detail}" if detail else kind)


class Fetcher(Protocol):
    def fetch(self, ref: SourceRef, slot: str, now: datetime) -> list[Offer]: ...
