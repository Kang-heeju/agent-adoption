from collections.abc import Callable

import httpx
import pytest

from agent_adoption.config import AGENT_PROFILES, FetchConfig
from agent_adoption.raw_fetch import fetch_raw

Handler = Callable[[httpx.Request], httpx.Response]
PRODUCT_HTML = "<html><head><title>상품</title></head><body><h1>스피커</h1>89,000원</body></html>"


def client_for(handler: Handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def html_response(body: str, status: int = 200, charset: str = "utf-8") -> httpx.Response:
    return httpx.Response(
        status,
        headers={"content-type": f"text/html; charset={charset}"},
        content=body.encode(charset),
    )


async def test_sends_the_ai_agent_user_agent() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["ua"] = request.headers["user-agent"]
        return html_response(PRODUCT_HTML)

    async with client_for(handler) as client:
        await fetch_raw("https://shop.example.com/p/1", FetchConfig(), client=client)
    assert "ChatGPT-User/1.0" in seen["ua"]


async def test_profile_selects_user_agent() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["ua"] = request.headers["user-agent"]
        return html_response(PRODUCT_HTML)

    async with client_for(handler) as client:
        config = FetchConfig(profile="browser")
        await fetch_raw("https://shop.example.com/p/1", config, client=client)
    assert seen["ua"] == AGENT_PROFILES["browser"].user_agent


async def test_successful_fetch_returns_html_and_metadata() -> None:
    async with client_for(lambda request: html_response(PRODUCT_HTML)) as client:
        outcome = await fetch_raw("https://shop.example.com/p/1", FetchConfig(), client=client)

    assert outcome.html == PRODUCT_HTML
    result = outcome.result
    assert result.status_code == 200
    assert result.final_url == "https://shop.example.com/p/1"
    assert result.content_type is not None and result.content_type.startswith("text/html")
    assert result.body_bytes == len(PRODUCT_HTML.encode("utf-8"))
    assert result.elapsed_ms is not None and result.elapsed_ms >= 0
    assert result.blocked is False
    assert result.error is None
    assert result.profile == "chatgpt-user"


async def test_follows_redirects_and_records_final_url() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "https://shop.example.com/new"})
        return html_response(PRODUCT_HTML)

    async with client_for(handler) as client:
        outcome = await fetch_raw("https://shop.example.com/old", FetchConfig(), client=client)
    assert outcome.result.final_url == "https://shop.example.com/new"
    assert outcome.result.requested_url == "https://shop.example.com/old"


async def test_marks_blocked_responses() -> None:
    async with client_for(lambda request: html_response("<html>denied</html>", 403)) as client:
        outcome = await fetch_raw("https://shop.example.com/p/1", FetchConfig(), client=client)
    assert outcome.result.blocked is True
    assert outcome.result.status_code == 403


async def test_decodes_korean_legacy_charset_declared_only_in_meta() -> None:
    body = (
        '<html><head><meta charset="euc-kr"><title>상품</title></head><body>똠방각하</body></html>'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        headers = {"content-type": "text/html"}
        return httpx.Response(200, headers=headers, content=body.encode("cp949"))

    async with client_for(handler) as client:
        outcome = await fetch_raw("https://shop.example.com/p/1", FetchConfig(), client=client)
    assert outcome.html is not None and "똠방각하" in outcome.html


async def test_non_html_responses_have_no_html_and_an_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF")

    async with client_for(handler) as client:
        outcome = await fetch_raw("https://shop.example.com/file.pdf", FetchConfig(), client=client)
    assert outcome.html is None
    assert "HTML" in (outcome.result.error or "")


async def test_oversized_bodies_are_cut_at_max_bytes() -> None:
    big = "<html><body>" + "가" * 5000 + "</body></html>"
    async with client_for(lambda request: html_response(big)) as client:
        outcome = await fetch_raw(
            "https://shop.example.com/p/1", FetchConfig(max_bytes=1000), client=client
        )
    assert outcome.result.body_bytes == 1000
    assert "max_bytes" in (outcome.result.error or "")
    assert outcome.html is not None


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (httpx.ReadTimeout("slow"), "시간 초과"),
        (httpx.ConnectError("refused"), "ConnectError"),
    ],
)
async def test_network_failures_are_recorded_not_raised(
    error: httpx.HTTPError, expected: str
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    async with client_for(handler) as client:
        outcome = await fetch_raw("https://shop.example.com/p/1", FetchConfig(), client=client)
    assert outcome.html is None
    assert outcome.result.status_code is None
    assert expected in (outcome.result.error or "")


async def test_creates_its_own_client_when_none_is_given(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = httpx.MockTransport(lambda request: html_response(PRODUCT_HTML))
    original = httpx.AsyncClient

    def patched(**kwargs: object) -> httpx.AsyncClient:
        assert kwargs["follow_redirects"] is True
        return original(transport=transport)

    monkeypatch.setattr("agent_adoption.raw_fetch.httpx.AsyncClient", patched)
    outcome = await fetch_raw("https://shop.example.com/p/1", FetchConfig())
    assert outcome.result.status_code == 200


def test_unknown_profile_is_rejected() -> None:
    with pytest.raises(ValueError, match="알 수 없는 프로필"):
        FetchConfig(profile="nope")
