import httpx
import pytest

from korm.sources.base import SourceError
from korm.sources.http import Http


def http_with(handler, **kw):
    return Http(httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda s: None, **kw)


@pytest.mark.parametrize("status, kind", [
    (403, "blocked"), (429, "blocked"), (498, "blocked"), (404, "not_found"), (500, "network"), (410, "network"),
])
def test_status_maps_to_kind(status, kind):
    http = http_with(lambda r: httpx.Response(status, text="x"))
    with pytest.raises(SourceError) as e:
        http.get_text("https://a.by/1")
    assert e.value.kind == kind


def test_timeout_is_network():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)
    with pytest.raises(SourceError) as e:
        http_with(handler).get_text("https://a.by/1")
    assert e.value.kind == "network"


def test_connect_error_is_network():
    def handler(request):
        raise httpx.ConnectError("no route", request=request)
    with pytest.raises(SourceError) as e:
        http_with(handler).get_json("https://a.by/1")
    assert e.value.kind == "network"


def test_get_json_on_html_is_changed():
    http = http_with(lambda r: httpx.Response(200, text="<html>hi</html>"))
    with pytest.raises(SourceError) as e:
        http.get_json("https://a.by/1")
    assert e.value.kind == "changed"


def test_get_json_and_params():
    seen = []
    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"ok": 1})
    assert http_with(handler).get_json("https://a.by/s", params={"q": "корм"}) == {"ok": 1}
    assert seen[0].url.params["q"] == "корм"
    assert "ru" in seen[0].headers["accept-language"]
    assert "Mozilla" in seen[0].headers["user-agent"]


def test_pause_between_same_host_requests():
    slept = []
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text="ok")))
    clock = iter([0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    http = Http(client, pause_s=1.0, sleep=slept.append, clock=lambda: next(clock))
    http.get_text("https://a.by/1")
    http.get_text("https://b.by/1")
    http.get_text("https://a.by/2")
    assert slept == [1.0]


def test_source_error_kind_is_checked():
    with pytest.raises(ValueError):
        SourceError("weird")
    assert SourceError("blocked", "403").kind == "blocked"
