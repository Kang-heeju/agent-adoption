"""HTTP GET exactly as a web-fetch AI agent does it: AI user agent, no JavaScript.

Failures (timeouts, refused connections, non-HTML, error statuses) are recorded
in the result's `error` field instead of raised, so one bad page never stops a
collection run. Error pages are still returned for diagnosis.

Redirects are followed one hop at a time so that every target is validated like
user input (no private addresses) and redirect bodies are never downloaded. With a
`guard` (URLs from the web, week 5) every hop's host must also resolve to public
addresses. `timeout_s` bounds the whole fetch, including redirects and a slowly
dripping body. `max_bytes` counts decompressed bytes, and the body is inflated
in bounded steps, so a small gzip bomb never expands past the limit in memory.
"""

import asyncio
import time
import zlib
from dataclasses import dataclass

import httpx

from agent_adoption.agent_tls import new_agent_client
from agent_adoption.blocking import detect_block
from agent_adoption.charsets import decode_html
from agent_adoption.config import FetchConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.models import RawFetchResult
from agent_adoption.net_guard import Resolver, ensure_public_url
from agent_adoption.urls import validate_url

_ACCEPT = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
_ACCEPT_ENCODING = "gzip, deflate"  # only what we can inflate in bounded steps
_GZIP_OR_ZLIB = 32 + zlib.MAX_WBITS  # zlib detects either header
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
    guard: Resolver | None = None,
) -> RawFetchOutcome:
    """Fetch `url` with the configured AI profile. Never raises for network errors."""
    if client is not None:
        return await _fetch(client, url, config, allow_private, guard)
    async with new_agent_client(config.timeout_s) as owned_client:
        return await _fetch(owned_client, url, config, allow_private, guard)


async def _fetch(
    client: httpx.AsyncClient,
    url: str,
    config: FetchConfig,
    allow_private: bool,
    guard: Resolver | None,
) -> RawFetchOutcome:
    identity: dict[str, object] = {
        "requested_url": url,
        "profile": config.profile,
        "user_agent": config.user_agent,
    }
    started = time.perf_counter()
    try:
        fetched = await download(client, url, config, allow_private=allow_private, guard=guard)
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
    guard: Resolver | None = None,
) -> Download:
    """GET with the AI profile, redirects validated hop by hop, within `timeout_s`.

    Raises `FetchError` with a user-facing message when there is no response to use.
    """
    try:
        async with asyncio.timeout(config.timeout_s):
            return await _follow_redirects(client, url, config, allow_private, accept, guard)
    except (TimeoutError, httpx.TimeoutException):
        raise FetchError(f"시간 초과 ({config.timeout_s}초 안에 받지 못함)") from None
    except httpx.HTTPError as exc:
        raise FetchError(f"요청 실패: {type(exc).__name__}: {exc}") from None


async def _follow_redirects(
    client: httpx.AsyncClient,
    url: str,
    config: FetchConfig,
    allow_private: bool,
    accept: str,
    guard: Resolver | None,
) -> Download:
    headers = {
        "User-Agent": config.user_agent,
        "Accept": accept,
        "Accept-Encoding": _ACCEPT_ENCODING,
    }
    request = client.build_request("GET", url, headers=headers)
    for _ in range(config.max_redirects + 1):
        await _check_resolved(str(request.url), guard)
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


async def _check_resolved(url: str, guard: Resolver | None) -> None:
    if guard is None:
        return
    try:
        await ensure_public_url(url, guard)
    except InvalidUrlError as exc:
        raise FetchError(f"요청하지 않았습니다 ({url}): {exc}") from None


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
    """Up to `max_bytes` of the decoded body, and whether there was more."""
    try:
        return await _read_stream(response, max_bytes)
    except httpx.StreamConsumed:  # already read into memory (an in-process transport)
        body = response.content
        return body[:max_bytes], len(body) > max_bytes


async def _read_stream(response: httpx.Response, max_bytes: int) -> tuple[bytes, bool]:
    inflater = _inflater(response.headers.get("content-encoding"))
    chunks: list[bytes] = []
    size = 0
    async for raw in response.aiter_raw():
        pending = raw
        while pending:
            room = max_bytes - size
            if inflater is None:
                piece, pending = pending[: room + 1], b""
            else:
                piece = inflater.decompress(pending, room + 1)
                pending = inflater.unconsumed_tail
            if len(piece) > room:
                chunks.append(piece[:room])
                return b"".join(chunks), True
            chunks.append(piece)
            size += len(piece)
    return b"".join(chunks), False


def _inflater(encoding: str | None) -> "_Inflater | None":
    name = (encoding or "identity").strip().lower()
    if name in ("", "identity"):
        return None
    if name in ("gzip", "x-gzip", "deflate"):
        return _Inflater(raw_fallback=name == "deflate")
    raise FetchError(f"지원하지 않는 압축 방식입니다 (content-encoding: {encoding})")


class _Inflater:
    """gzip/zlib decompression with an output limit per call. For `deflate`, a
    body without the zlib header (raw DEFLATE, sent by some servers) is retried
    as such, the way httpx's own decoder does."""

    def __init__(self, *, raw_fallback: bool) -> None:
        self._decompressor = zlib.decompressobj(_GZIP_OR_ZLIB)
        self._raw_fallback = raw_fallback
        self._started = False

    @property
    def unconsumed_tail(self) -> bytes:
        return self._decompressor.unconsumed_tail

    def decompress(self, data: bytes, limit: int) -> bytes:
        try:
            piece = self._decompressor.decompress(data, limit)
        except zlib.error as exc:
            if self._raw_fallback and not self._started:
                self._raw_fallback = False
                self._decompressor = zlib.decompressobj(-zlib.MAX_WBITS)
                return self.decompress(data, limit)
            raise FetchError(f"압축 해제 실패: {exc}") from None
        self._started = True
        return piece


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
