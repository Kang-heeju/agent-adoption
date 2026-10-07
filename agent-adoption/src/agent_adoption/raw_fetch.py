"""HTTP GET exactly as a web-fetch AI agent does it: AI user agent, no JavaScript.

Failures (timeouts, refused connections, non-HTML, error statuses) are recorded
in the result's `error` field instead of raised, so one bad page never stops a
collection run. Error pages are still returned for diagnosis.

Redirects are followed one hop at a time so that every target is validated like
user input (no private addresses) and redirect bodies are never downloaded.
`timeout_s` bounds the whole fetch, including redirects and a slowly dripping body.
"""

import asyncio
import time
from dataclasses import dataclass

import httpx

from agent_adoption.blocking import detect_block
from agent_adoption.charsets import decode_html
from agent_adoption.config import FetchConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.models import RawFetchResult
from agent_adoption.urls import validate_url

_ACCEPT = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
_FIRST_ERROR_STATUS = 400


class FetchError(Exception):
    """The fetch got no response to use; the message is user-facing."""


@dataclass(frozen=True)
class RawFetchOutcome:
    result: RawFetchResult
    html: str | None


@dataclass(frozen=True)
class Download:
    response: httpx.Response
    body: bytes
    overflowed: bool


async def fetch_raw(
    url: str,
    config: FetchConfig,
    *,
    client: httpx.AsyncClient | None = None,
    allow_private: bool = False,
) -> RawFetchOutcome:
    """Fetch `url` with the configured AI profile. Never raises for network errors."""
    if client is not None:
        return await _fetch(client, url, config, allow_private)
    async with httpx.AsyncClient(follow_redirects=False, timeout=config.timeout_s) as owned_client:
        return await _fetch(owned_client, url, config, allow_private)


async def _fetch(
    client: httpx.AsyncClient, url: str, config: FetchConfig, allow_private: bool
) -> RawFetchOutcome:
    identity: dict[str, object] = {
        "requested_url": url,
        "profile": config.profile,
        "user_agent": config.user_agent,
    }
    started = time.perf_counter()
    try:
        fetched = await download(client, url, config, allow_private=allow_private)
    except FetchError as exc:
        return _failure(identity, str(exc), started)
    return _outcome(identity, fetched, config, started)


async def download(
    client: httpx.AsyncClient,
    url: str,
    config: FetchConfig,
    *,
    allow_private: bool = False,
    accept: str = _ACCEPT,
) -> Download:
    """GET with the AI profile, redirects validated hop by hop, within `timeout_s`.

    Raises `FetchError` with a user-facing message when there is no response to use.
    """
    try:
        async with asyncio.timeout(config.timeout_s):
            return await _follow_redirects(client, url, config, allow_private, accept)
    except (TimeoutError, httpx.TimeoutException):
        raise FetchError(f"시간 초과 ({config.timeout_s}초 안에 받지 못함)") from None
    except httpx.HTTPError as exc:
        raise FetchError(f"요청 실패: {type(exc).__name__}: {exc}") from None


async def _follow_redirects(
    client: httpx.AsyncClient, url: str, config: FetchConfig, allow_private: bool, accept: str
) -> Download:
    headers = {"User-Agent": config.user_agent, "Accept": accept}
    request = client.build_request("GET", url, headers=headers)
    for _ in range(config.max_redirects + 1):
        response = await client.send(request, stream=True, follow_redirects=False)
        try:
            if response.next_request is None:
                body, overflowed = await _read_limited(response, config.max_bytes)
                return Download(response, body, overflowed)
        finally:
            await response.aclose()  # a redirect's body is discarded unread
        request = response.next_request
        _check_redirect_target(str(request.url), allow_private)
    raise FetchError(f"리다이렉트가 {config.max_redirects}회를 넘었습니다.")


def _check_redirect_target(url: str, allow_private: bool) -> None:
    try:
        validate_url(url, allow_private=allow_private)
    except InvalidUrlError as exc:
        raise FetchError(f"리다이렉트 대상을 따라가지 않았습니다 ({url}): {exc}") from None


def _outcome(
    identity: dict[str, object], fetched: Download, config: FetchConfig, started: float
) -> RawFetchOutcome:
    response = fetched.response
    content_type = response.headers.get("content-type")
    html, encoding = (
        decode_html(fetched.body, response.charset_encoding)
        if _is_html(content_type)
        else (None, None)
    )
    verdict = detect_block(response.status_code, response.headers, html or "")
    result = RawFetchResult.model_validate(
        {
            **identity,
            "final_url": str(response.url),
            "status_code": response.status_code,
            "content_type": content_type,
            "encoding": encoding,
            "elapsed_ms": _elapsed_ms(started),
            "body_bytes": len(fetched.body),
            "blocked": verdict.blocked,
            "block_reason": verdict.reason,
            "error": _body_error(response.status_code, html, content_type, fetched, config),
        }
    )
    return RawFetchOutcome(result=result, html=html)


async def _read_limited(response: httpx.Response, max_bytes: int) -> tuple[bytes, bool]:
    chunks: list[bytes] = []
    size = 0
    async for chunk in response.aiter_bytes():
        if size + len(chunk) > max_bytes:
            chunks.append(chunk[: max_bytes - size])
            return b"".join(chunks), True
        chunks.append(chunk)
        size += len(chunk)
    return b"".join(chunks), False


def _is_html(content_type: str | None) -> bool:
    if content_type is None:
        return True  # many servers omit it; try to read the body as HTML
    lowered = content_type.lower()
    return "html" in lowered or "xml" in lowered


def _body_error(
    status_code: int,
    html: str | None,
    content_type: str | None,
    fetched: Download,
    config: FetchConfig,
) -> str | None:
    if status_code >= _FIRST_ERROR_STATUS:
        return f"HTTP {status_code} 오류 응답"
    if html is None:
        return f"HTML이 아닌 응답입니다 (content-type: {content_type})"
    if fetched.overflowed:
        return f"본문이 max_bytes({config.max_bytes})를 넘어 잘렸습니다"
    return None


def _failure(identity: dict[str, object], message: str, started: float) -> RawFetchOutcome:
    result = RawFetchResult.model_validate(
        {**identity, "elapsed_ms": _elapsed_ms(started), "error": message}
    )
    return RawFetchOutcome(result=result, html=None)


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
