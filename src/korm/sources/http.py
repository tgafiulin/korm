"""HTTP для площадок: обычные заголовки браузера, паузы, коды ответа → SourceError."""
from __future__ import annotations

import json
import time
from typing import Any, Callable
from urllib.parse import urlsplit

import httpx

from korm.sources.base import SourceError

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept-Language": "ru-BY,ru;q=0.9",
}
BLOCKED = {401, 403, 429, 498}


class Http:
    def __init__(
        self,
        client: httpx.Client | None = None,
        pause_s: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.client = client or httpx.Client(timeout=httpx.Timeout(30.0), follow_redirects=True)
        self.pause_s = pause_s
        self.sleep = sleep
        self.clock = clock
        self._last: dict[str, float] = {}

    def _wait_turn(self, host: str) -> None:
        last = self._last.get(host)
        if last is not None:
            left = self.pause_s - (self.clock() - last)
            if left > 0:
                self.sleep(left)

    def _get(self, url: str, params: dict | None) -> httpx.Response:
        host = urlsplit(url).hostname or ""
        self._wait_turn(host)
        try:
            r = self.client.get(url, params=params, headers=HEADERS)
        except httpx.TimeoutException as e:
            raise SourceError("network", f"таймаут {url}") from e
        except httpx.HTTPError as e:
            raise SourceError("network", f"{type(e).__name__} {url}") from e
        finally:
            self._last[host] = self.clock()
        if r.status_code in BLOCKED:
            raise SourceError("blocked", f"HTTP {r.status_code} {url}")
        if r.status_code == 404:
            raise SourceError("not_found", f"HTTP 404 {url}")
        if r.status_code >= 400:
            raise SourceError("network", f"HTTP {r.status_code} {url}")
        return r

    def get_text(self, url: str, params: dict | None = None) -> str:
        return self._get(url, params).text

    def get_json(self, url: str, params: dict | None = None) -> Any:
        r = self._get(url, params)
        try:
            return json.loads(r.text)
        except ValueError as e:
            raise SourceError("changed", f"ответ не JSON: {url}") from e

    def close(self) -> None:
        self.client.close()
