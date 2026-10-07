from collections.abc import Callable

import httpx
import pytest

from agent_adoption.config import FetchConfig
from agent_adoption.site_files import (
    LLMS_TXT,
    ROBOTS_TXT,
    fetch_site_file,
    site_file_url,
)

Handler = Callable[[httpx.Request], httpx.Response]
PAGE = "https://shop.example.com/goods/1?no=3#top"
ROBOTS = "User-agent: GPTBot\nDisallow: /\n"


def client_for(handler: Handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def text_response(body: str, status: int = 200, content_type: str = "text/plain") -> httpx.Response:
    return httpx.Response(status, headers={"content-type": content_type}, content=body.encode())


async def fetch(handler: Handler, name: str = ROBOTS_TXT, **kwargs: object):  # type: ignore[no-untyped-def]
    async with client_for(handler) as client:
        return await fetch_site_file(PAGE, name, FetchConfig(), client=client, **kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("page", "expected"),
    [
        (PAGE, "https://shop.example.com/robots.txt"),
        ("http://localhost:8000/a/b", "http://localhost:8000/robots.txt"),
    ],
)
def test_site_files_live_at_the_site_root(page: str, expected: str) -> None:
    assert site_file_url(page, ROBOTS_TXT) == expected


async def test_found_file_keeps_its_text_and_uses_the_ai_user_agent() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["ua"] = request.headers["user-agent"]
        seen["url"] = str(request.url)
        return text_response(ROBOTS)

    outcome = await fetch(handler)
    assert outcome.result.found
    assert outcome.result.status_code == 200
    assert outcome.result.error is None
    assert outcome.text == ROBOTS
    assert "ChatGPT-User" in seen["ua"]
    assert seen["url"] == "https://shop.example.com/robots.txt"


async def test_missing_file_is_not_an_error() -> None:
    outcome = await fetch(lambda request: text_response("Not found", status=404))
    assert not outcome.result.found
    assert outcome.result.error is None
    assert outcome.text is None


async def test_refused_file_is_recorded_as_an_error() -> None:
    outcome = await fetch(lambda request: text_response("denied", status=403))
    assert not outcome.result.found
    assert outcome.result.error == "HTTP 403 응답"


async def test_html_fallback_page_does_not_count_as_the_file() -> None:
    home = "<!doctype html><html><body>쇼핑몰 홈</body></html>"
    outcome = await fetch(lambda request: text_response(home, content_type="text/html"), LLMS_TXT)
    assert not outcome.result.found
    assert outcome.text is None


async def test_html_body_without_a_content_type_does_not_count_either() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"  <html><body>home</body></html>")

    outcome = await fetch(handler, LLMS_TXT)
    assert not outcome.result.found


async def test_a_text_file_served_as_html_still_counts() -> None:
    outcome = await fetch(lambda request: text_response(ROBOTS, content_type="text/html"))
    assert outcome.result.found
    assert outcome.text == ROBOTS


async def test_markdown_starting_with_a_comment_still_counts() -> None:
    llms = "<!-- Generated -->\n# 몰\n"
    outcome = await fetch(
        lambda request: text_response(llms, content_type="text/markdown"), LLMS_TXT
    )
    assert outcome.result.found


async def test_an_html_page_behind_a_leading_comment_does_not_count() -> None:
    home = "<!-- build 42 -->\n<!DOCTYPE html><html><body>home</body></html>"
    outcome = await fetch(lambda request: text_response(home, content_type="text/plain"), LLMS_TXT)
    assert not outcome.result.found


async def test_a_file_cut_at_the_size_limit_drops_its_incomplete_last_line() -> None:
    robots = "User-agent: *\nDisallow: /admin/\n"
    cut_at = len("User-agent: *\nDisallow: /")
    async with client_for(lambda request: text_response(robots)) as client:
        outcome = await fetch_site_file(
            PAGE, ROBOTS_TXT, FetchConfig(max_bytes=cut_at), client=client
        )
    assert outcome.result.found
    assert outcome.result.truncated
    assert outcome.text == "User-agent: *\n"


async def test_network_failure_is_recorded_not_raised() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    outcome = await fetch(handler)
    assert not outcome.result.found
    assert outcome.result.error is not None and "ConnectError" in outcome.result.error


async def test_redirects_are_followed_but_still_validated() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(301, headers={"location": "http://127.0.0.1/robots.txt"})
        return text_response(ROBOTS)

    outcome = await fetch(handler)
    assert not outcome.result.found
    assert outcome.result.error is not None and "리다이렉트" in outcome.result.error


async def test_bytes_are_decoded_leniently_without_a_bom() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, headers={"content-type": "text/plain"}, content=b"\xef\xbb\xbfUser-agent: *\n\xff"
        )

    outcome = await fetch(handler)
    assert outcome.text is not None and outcome.text.startswith("User-agent: *")
