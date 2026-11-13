import httpx
import pytest

from agent_adoption.compete.serp import SERPAPI_URL, SearchError, SerpApiSearch

KEY = "secret-key-123"


def search_with(handler: httpx.MockTransport) -> SerpApiSearch:
    return SerpApiSearch(api_key=KEY, transport=handler)


async def test_asks_korean_google_and_parses_organic_results() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "organic_results": [
                    {
                        "position": 1,
                        "title": " 두유 A ",
                        "link": "https://a.com/1",
                        "snippet": "맛",
                    },
                    {"position": 2, "title": "두유 B", "link": "https://b.com/2"},
                    {"position": "3", "title": "bad", "link": "https://c.com"},
                    {"position": 0, "title": "bad", "link": "https://d.com"},
                    "junk",
                ]
            },
        )

    hits = await search_with(httpx.MockTransport(handle))("두유 추천", 7, 10)
    params = seen[0].url.params
    assert str(seen[0].url).startswith(SERPAPI_URL)
    assert params["q"] == "두유 추천" and params["num"] == "7" and params["start"] == "10"
    assert params["hl"] == "ko" and params["gl"] == "kr" and params["api_key"] == KEY
    assert [(hit.position, hit.title, hit.snippet) for hit in hits] == [
        (1, "두유 A", "맛"),
        (2, "두유 B", ""),
    ]


async def test_no_results_is_an_empty_list() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={}))
    assert await search_with(transport)("q", 5) == ()


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(401, json={"error": "Invalid API key."}), "HTTP 401"),
        (httpx.Response(200, json={"error": "rate limited"}), "rate limited"),
        (httpx.Response(502, text="<html>bad gateway</html>"), "JSON이 아닙니다"),
        (httpx.Response(200, json=[1, 2]), "형식"),
    ],
)
async def test_errors_are_reported_without_the_key(response: httpx.Response, message: str) -> None:
    transport = httpx.MockTransport(lambda request: response)
    with pytest.raises(SearchError, match=message) as caught:
        await search_with(transport)("q", 5)
    assert KEY not in str(caught.value)


async def test_network_failure_hides_the_request_url() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {request.url}")

    with pytest.raises(SearchError, match="ConnectError") as caught:
        await search_with(httpx.MockTransport(fail))("q", 5)
    assert KEY not in str(caught.value)


async def test_a_timed_out_search_is_retried_once() -> None:
    # 11/13: two of 19 searches hit ReadTimeout and left pages without competitors
    attempts: list[int] = []

    def slow_then_ok(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            raise httpx.ReadTimeout("slow")
        return httpx.Response(200, json={"organic_results": []})

    assert await search_with(httpx.MockTransport(slow_then_ok))("q", 5) == ()
    assert len(attempts) == 2


async def test_a_search_that_keeps_timing_out_fails() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    with pytest.raises(SearchError, match="ReadTimeout"):
        await search_with(httpx.MockTransport(slow))("q", 5)
