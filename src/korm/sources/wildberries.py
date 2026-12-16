"""Wildberries (wildberries.by): страница «Предложения продавцов» в видимом окне Chromium.

Обычный HTTP-запрос получает 498 и страницу «Проверяем браузер» (антибот). В обычном видимом
окне Playwright со штатными настройками проверка проходит сама за несколько секунд — ничего
не нажимаем и не маскируем. Не прошла за 20 с → blocked.

Берём https://www.wildberries.by/catalog/<id>/other-sellers: первая строка — наша карточка,
дальше другие продавцы того же товара (у них свои артикулы). Цена — минимальная; ссылка — на
страницу продавцов самого дешёвого артикула: там он основной, остальные списком (решение
владельца 16.12.2026). Каждая строка — блок productLine--<хеш> со ссылкой /catalog/<id>/detail.aspx
и ценой productLinePriceNow--<хеш>; продавцы — li.item--<хеш> с ценой priceNow--<хеш>.
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from decimal import Decimal
from typing import Callable, Protocol

from bs4 import BeautifulSoup

from korm.catalog import SourceRef, people_url
from korm.money import money
from korm.sources.base import Offer, SourceError

SELLERS_URL = "https://www.wildberries.by/catalog/{id}/other-sellers"
TIMEOUT_S = 20
BYN = re.compile(r"(\d[\d\s\u00a0\u202f]*(?:[.,]\d{1,2})?)\s*BYN")
SOLD_OUT = ("нет в наличии", "товар закончился", "закончился")
LINE = re.compile(r"^productLine--")          # наша карточка
ITEM = re.compile(r"^item--")                  # строки других продавцов: li.item--<хеш>
LINE_PRICE = re.compile(r"^(productLinePriceNow|priceNow)--")
ARTICLE = re.compile(r"/catalog/(\d+)/detail")


class PageGetter(Protocol):
    def page_html(self, url: str, ready: Callable[[str], bool], timeout_s: float) -> str: ...


def is_check_page(html: str) -> bool:
    return "__wbaas/challenges" in html or "Проверяем браузер" in html


def _byn(text: str) -> Decimal | None:
    m = BYN.search(text)
    return money(re.sub(r"[\s\u00a0\u202f]", "", m.group(1))) if m else None


def parse_sellers(html: str) -> list[tuple[int, Decimal]]:
    """[(артикул, цена)] — первой идёт наша карточка; строки без цены пропускаются."""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for line in [*soup.find_all(class_=LINE), *soup.find_all("li", class_=ITEM)]:
        link = line.find("a", href=ARTICLE)
        price_tag = line.find(class_=LINE_PRICE)
        if link is None or price_tag is None:
            continue
        price = _byn(price_tag.get_text(" ", strip=True))
        if price is not None:
            out.append((int(ARTICLE.search(link["href"]).group(1)), price))
    return out


def _sold_out(html: str) -> bool:
    text = BeautifulSoup(html, "html.parser").get_text(" ", strip=True).lower()
    return any(s in text for s in SOLD_OUT)


def _ready(html: str) -> bool:
    return not is_check_page(html) and (bool(parse_sellers(html)) or _sold_out(html))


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
        url = SELLERS_URL.format(id=ref.id)
        html = self.pages.page_html(url, _ready, TIMEOUT_S)
        if is_check_page(html):
            raise SourceError("blocked", f"Wildberries: проверка браузера не прошла за {TIMEOUT_S} с")
        sellers = parse_sellers(html)
        card = people_url(ref)
        if not sellers:
            if _sold_out(html):
                return [Offer(slot=slot, site="wildberries", shop="Wildberries", price=None, in_stock=False,
                              url=url, checked_at=now, card=card)]
            raise SourceError("changed", f"Wildberries: цены не найдены: {url}")
        article, price = min(sellers, key=lambda s: s[1])
        n = len(sellers)
        note = f"от, {n} {_plural(n)}" if n > 1 else None
        return [Offer(slot=slot, site="wildberries", shop="Wildberries", price=price, in_stock=True,
                      url=SELLERS_URL.format(id=article), checked_at=now, note=note, card=card)]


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
