import asyncio
import codecs
from collections.abc import AsyncIterator, Callable

import httpx
import pytest

from agent_adoption.config import AGENT_PROFILES, FetchConfig
from agent_adoption.raw_fetch import RawFetchOutcome, fetch_raw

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
        assert kwargs["follow_redirects"] is False  # redirects are checked hop by hop
        return original(transport=transport)

    monkeypatch.setattr("agent_adoption.raw_fetch.httpx.AsyncClient", patched)
    outcome = await fetch_raw("https://shop.example.com/p/1", FetchConfig())
    assert outcome.result.status_code == 200


def test_unknown_profile_is_rejected() -> None:
    with pytest.raises(ValueError, match="알 수 없는 프로필"):
        FetchConfig(profile="nope")


class TestRedirectSafety:
    async def test_redirect_to_a_private_address_is_refused_before_requesting_it(self) -> None:
        requested: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requested.append(str(request.url))
            if request.url.host == "shop.example.com":
                return httpx.Response(302, headers={"location": "http://169.254.169.254/latest"})
            return html_response("<html>SECRET</html>")

        async with client_for(handler) as client:
            outcome = await fetch_raw("https://shop.example.com/p", FetchConfig(), client=client)

        assert requested == ["https://shop.example.com/p"]
        assert outcome.html is None
        assert "리다이렉트" in (outcome.result.error or "")

    async def test_private_redirects_are_followed_when_allowed(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.port == 8000:
                return httpx.Response(302, headers={"location": "http://127.0.0.1:9000/p"})
            return html_response(PRODUCT_HTML)

        async with client_for(handler) as client:
            outcome = await fetch_raw(
                "http://127.0.0.1:8000/p", FetchConfig(), client=client, allow_private=True
            )
        assert outcome.result.final_url == "http://127.0.0.1:9000/p"
        assert outcome.html == PRODUCT_HTML

    async def test_redirect_bodies_are_never_downloaded(self) -> None:
        read_redirect_body = False

        async def redirect_body() -> AsyncIterator[bytes]:
            nonlocal read_redirect_body
            read_redirect_body = True
            yield b"x" * 100_000

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/old":
                headers = {"location": "https://shop.example.com/new"}
                return httpx.Response(302, headers=headers, content=redirect_body())
            return html_response(PRODUCT_HTML)

        async with client_for(handler) as client:
            outcome = await fetch_raw("https://shop.example.com/old", FetchConfig(), client=client)
        assert outcome.html == PRODUCT_HTML
        assert read_redirect_body is False

    async def test_too_many_redirects_is_an_error(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            step = int(request.url.params.get("n", "0"))
            return httpx.Response(302, headers={"location": f"/loop?n={step + 1}"})

        async with client_for(handler) as client:
            outcome = await fetch_raw(
                "https://shop.example.com/loop", FetchConfig(max_redirects=3), client=client
            )
        assert outcome.html is None
        assert "리다이렉트" in (outcome.result.error or "")


async def test_timeout_limits_the_whole_download_not_each_chunk() -> None:
    async def drip() -> AsyncIterator[bytes]:
        yield b"<html><body>"
        while True:  # a server that keeps sending a byte now and then, forever
            await asyncio.sleep(0.02)
            yield b"a"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/html"}, content=drip())

    async with client_for(handler) as client:
        outcome = await fetch_raw(
            "https://shop.example.com/p", FetchConfig(timeout_s=0.2), client=client
        )
    assert outcome.html is None
    assert "시간 초과" in (outcome.result.error or "")


@pytest.mark.parametrize("status", [404, 500, 503])
async def test_http_error_pages_are_kept_for_diagnosis_but_marked_as_errors(status: int) -> None:
    error_page = "<html><body><h1>페이지 오류</h1></body></html>"
    async with client_for(lambda request: html_response(error_page, status)) as client:
        outcome = await fetch_raw("https://shop.example.com/p", FetchConfig(), client=client)
    assert outcome.html == error_page
    assert f"HTTP {status}" in (outcome.result.error or "")


class TestCharsetDecoding:
    @staticmethod
    async def fetch(body: bytes, content_type: str) -> RawFetchOutcome:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, headers={"content-type": content_type}, content=body)

        async with client_for(handler) as client:
            return await fetch_raw("https://shop.example.com/p", FetchConfig(), client=client)

    async def test_records_the_encoding_used(self) -> None:
        body = '<meta charset="euc-kr"><p>똠방각하</p>'.encode("cp949")
        outcome = await self.fetch(body, "text/html")
        assert outcome.html is not None and "똠방각하" in outcome.html
        assert outcome.result.encoding == "cp949"

    @pytest.mark.parametrize("header_charset", ["x-unknown", "idna", "rot13"])
    async def test_unusable_header_charset_falls_back_to_meta(self, header_charset: str) -> None:
        body = '<meta charset="euc-kr"><p>상품 100원</p>'.encode("cp949")
        outcome = await self.fetch(body, f"text/html; charset={header_charset}")
        assert outcome.html is not None and "상품 100원" in outcome.html

    async def test_meta_charset_with_spaces_is_recognized(self) -> None:
        body = '<meta charset = "euc-kr"><p>상품 100원</p>'.encode("cp949")
        outcome = await self.fetch(body, "text/html")
        assert outcome.html is not None and "상품 100원" in outcome.html

    async def test_http_equiv_content_type_meta_is_recognized(self) -> None:
        meta = '<meta http-equiv="Content-Type" content="text/html; charset=euc-kr">'
        outcome = await self.fetch(f"{meta}<p>상품</p>".encode("cp949"), "text/html")
        assert outcome.html is not None and "<p>상품</p>" in outcome.html

    async def test_byte_order_mark_wins_over_other_declarations(self) -> None:
        body = codecs.BOM_UTF16_LE + "<p>상품 100원</p>".encode("utf-16-le")
        outcome = await self.fetch(body, "text/html; charset=utf-8")
        assert outcome.html is not None and "상품 100원" in outcome.html
