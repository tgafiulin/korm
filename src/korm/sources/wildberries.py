"""Wildberries (wildberries.by): карточка в видимом окне Chromium.

Обычный HTTP-запрос получает 498 и страницу «Проверяем браузер» (антибот). В обычном видимом
окне Playwright со штатными настройками проверка проходит сама за несколько секунд — ничего
не нажимаем и не маскируем. Не прошла за 20 с → blocked.

Цена — элемент с классом priceBlockFinalPrice--<хеш>. На карточке бывает «Все N предложений
от X BYN» (другие продавцы того же товара): берём минимальную цену по карточке.
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from decimal import Decimal
from typing import Callable, Protocol

from bs4 import BeautifulSoup

from korm.catalog import SourceRef
from korm.money import money
from korm.sources.base import Offer, SourceError

CARD_URL = "https://www.wildberries.by/catalog/{id}/detail.aspx"
TIMEOUT_S = 20
BYN = re.compile(r"(\d[\d\s  ]*(?:[.,]\d{1,2})?)\s*BYN")
OTHERS = re.compile(r"Все\s+(\d+)\s+предложени\w*\s+от\s+(\d[\d\s  ]*(?:[.,]\d{1,2})?)\s*BYN")
SOLD_OUT = ("нет в наличии", "товар закончился", "закончился")
FINAL_PRICE = re.compile(r"^priceBlockFinalPrice--")
LINE_PRICE = re.compile(r"^productLinePriceNow--")


class PageGetter(Protocol):
    def page_html(self, url: str, ready: Callable[[str], bool], timeout_s: float) -> str: ...


def is_check_page(html: str) -> bool:
    return "__wbaas/challenges" in html or "Проверяем браузер" in html


def _byn(text: str) -> Decimal | None:
    m = BYN.search(text)
    return money(re.sub(r"[\s  ]", "", m.group(1))) if m else None


def parse_others(html: str) -> tuple[int, Decimal] | None:
    text = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
    m = OTHERS.search(text)
    if not m:
        return None
    return int(m.group(1)), money(re.sub(r"[\s  ]", "", m.group(2)))


def parse_card(html: str) -> tuple[Decimal | None, bool]:
    """(цена, в наличии). Цены нет и нет пометки «нет в наличии» → (None, True): разметка сменилась."""
    soup = BeautifulSoup(html, "html.parser")
    tag = soup.find(class_=FINAL_PRICE) or soup.find(class_=LINE_PRICE)
    price = _byn(tag.get_text(" ", strip=True)) if tag is not None else None
    if price is None:
        text = soup.get_text(" ", strip=True).lower()
        if any(s in text for s in SOLD_OUT):
            return None, False
        return None, True
    others = parse_others(html)
    if others and others[1] < price:
        price = others[1]
    return price, True


def _ready(html: str) -> bool:
    if is_check_page(html):
        return False
    price, in_stock = parse_card(html)
    return price is not None or not in_stock


def _plural(n: int) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return "предложение"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "предложения"
    return "предложений"


class WildberriesFetcher:
    def __init__(self, pages: PageGetter):
        self.pages = pages

    def fetch(self, ref: SourceRef, slot: str, now: datetime) -> list[Offer]:
        url = CARD_URL.format(id=ref.id)
        html = self.pages.page_html(url, _ready, TIMEOUT_S)
        if is_check_page(html):
            raise SourceError("blocked", f"Wildberries: проверка браузера не прошла за {TIMEOUT_S} с")
        price, in_stock = parse_card(html)
        if price is None and in_stock:
            raise SourceError("changed", f"Wildberries: цена не найдена: {url}")
        note = None
        others = parse_others(html) if price is not None else None
        if others and others[1] <= price:
            note = f"от, {others[0]} {_plural(others[0])}"
        return [Offer(slot=slot, site="wildberries", shop="Wildberries", price=price, in_stock=in_stock,
                      url=url, checked_at=now, note=note)]


class PlaywrightPages:
    """Один видимый Chromium (штатные настройки) на весь сбор; открывается при первом запросе."""

    def __init__(self, sleep: Callable[[float], None] = time.sleep, settle_s: float = 3.0):
        self.sleep = sleep
        self.settle_s = settle_s
        self._pw = None
        self._browser = None
        self._page = None

    def _open(self):
        if self._page is None:
            from playwright.sync_api import sync_playwright

            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch(headless=False)
            self._page = self._browser.new_page()
        return self._page

    def page_html(self, url: str, ready: Callable[[str], bool], timeout_s: float) -> str:
        from playwright.sync_api import Error as PlaywrightError

        try:
            page = self._open()
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            deadline = time.monotonic() + timeout_s
            html = self._content(page)
            while not ready(html) and time.monotonic() < deadline:
                self.sleep(1.0)
                html = self._content(page)
            if ready(html):
                # блоки вроде «Все N предложений от …» дорисовываются после основной цены
                self.sleep(self.settle_s)
                html = self._content(page) or html
            return html
        except PlaywrightError as e:
            raise SourceError("network", f"браузер: {e}") from e

    @staticmethod
    def _content(page) -> str:
        from playwright.sync_api import Error as PlaywrightError

        try:
            return page.content()
        except PlaywrightError:
            return ""  # страница как раз перезагружается после проверки

    def close(self) -> None:
        for closer in (self._browser, self._pw):
            if closer is not None:
                try:
                    closer.close() if closer is self._browser else closer.stop()
                except Exception:
                    pass
        self._pw = self._browser = self._page = None
