from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from korm.sources.http import Http

FIXTURES = Path(__file__).parent.parent / "fixtures"
NOW = datetime(2026, 12, 16, 9, 0, tzinfo=ZoneInfo("Europe/Minsk"))


@pytest.fixture
def http_body():
    """Http, который на любой запрос отвечает 200 с данным телом (байты или строка)."""
    def make(body, status=200):
        content = body if isinstance(body, bytes) else body.encode("utf-8")
        transport = httpx.MockTransport(lambda r: httpx.Response(status, content=content,
                                                                 headers={"content-type": "text/html; charset=utf-8"}))
        return Http(httpx.Client(transport=transport), sleep=lambda s: None)
    return make
