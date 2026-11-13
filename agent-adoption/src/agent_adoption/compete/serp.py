"""Google search results through SerpApi (https://serpapi.com/search-api).

Google's own search API takes no new sign-ups and Bing's was retired in 2025-08,
so SerpApi's free tier (250 searches a month) supplies the result lists. Results
are Korean Google (google.co.kr, hl=ko, gl=kr): the richest Korean index, and the
shape agents see (title, URL, snippet) is the same whatever engine they use.

The API key is sent as a query parameter, so error messages never include the
request URL or the exception text that may carry it.
"""

from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from agent_adoption.models import SearchHit

SERPAPI_URL = "https://serpapi.com/search.json"
SERPAPI_KEY_ENV = "SERPAPI_API_KEY"
ENGINE = "google (serpapi, google.co.kr, hl=ko, gl=kr)"
_TIMEOUT_S = 60.0  # 11/13: 2 of 19 searches took over 30 s
_ATTEMPTS = 2  # a timed-out search is tried once more
_MAX_NUM = 20


class SearchError(Exception):
    """The search gave no result list; the message is user-facing and key-free."""


class SearchFn(Protocol):
    async def __call__(self, query: str, count: int, start: int = 0) -> tuple[SearchHit, ...]: ...


@dataclass(frozen=True)
class SerpApiSearch:
    api_key: str
    transport: httpx.AsyncBaseTransport | None = None  # tests pass httpx.MockTransport

    async def __call__(self, query: str, count: int, start: int = 0) -> tuple[SearchHit, ...]:
        """Results from `start` (0: first page). Google returns about 10 a page."""
        params = {
            "engine": "google",
            "q": query,
            "google_domain": "google.co.kr",
            "hl": "ko",
            "gl": "kr",
            "num": str(min(max(count, 1), _MAX_NUM)),
            "start": str(max(start, 0)),
            "api_key": self.api_key,
        }
        async with httpx.AsyncClient(timeout=_TIMEOUT_S, transport=self.transport) as client:
            response = await _get(client, params)
        return parse_results(response)


async def _get(client: httpx.AsyncClient, params: dict[str, str]) -> httpx.Response:
    for attempt in range(1, _ATTEMPTS + 1):
        try:
            return await client.get(SERPAPI_URL, params=params)
        except httpx.TimeoutException as exc:
            if attempt == _ATTEMPTS:
                raise SearchError(f"검색 요청 실패: {type(exc).__name__}") from None
        except httpx.HTTPError as exc:
            raise SearchError(f"검색 요청 실패: {type(exc).__name__}") from None
    raise AssertionError("unreachable")  # the loop always returns or raises


def parse_results(response: httpx.Response) -> tuple[SearchHit, ...]:
    try:
        data = response.json()
    except ValueError:
        raise SearchError(f"검색 응답이 JSON이 아닙니다 (HTTP {response.status_code}).") from None
    if not isinstance(data, dict):
        raise SearchError("검색 응답 형식이 올바르지 않습니다.")
    if response.status_code >= 400 or data.get("error"):
        detail = str(data.get("error") or "")[:200]
        raise SearchError(f"검색 실패 (HTTP {response.status_code}): {detail}")
    organic = data.get("organic_results") or []
    hits = [_hit(entry) for entry in organic if isinstance(entry, dict)]
    return tuple(hit for hit in hits if hit is not None)


def _hit(entry: dict[str, Any]) -> SearchHit | None:
    link, title, position = entry.get("link"), entry.get("title"), entry.get("position")
    if not isinstance(link, str) or not isinstance(title, str) or not isinstance(position, int):
        return None
    if position < 1:
        return None
    snippet = entry.get("snippet")
    return SearchHit(
        position=position,
        title=title.strip(),
        url=link.strip(),
        snippet=snippet.strip() if isinstance(snippet, str) else "",
    )
