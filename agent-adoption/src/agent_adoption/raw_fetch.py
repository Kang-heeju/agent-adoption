"""HTTP GET exactly as a web-fetch AI agent does it: AI user agent, no JavaScript.

Failures (timeouts, refused connections, non-HTML) are recorded in the result's
`error` field instead of raised, so one bad page never stops a collection run.
"""

import re
import time
from dataclasses import dataclass

import httpx

from agent_adoption.blocking import detect_block
from agent_adoption.config import FetchConfig
from agent_adoption.models import RawFetchResult

_ACCEPT = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
_META_CHARSET = re.compile(rb"""<meta[^>]+charset=["']?([A-Za-z0-9_\-]+)""", re.IGNORECASE)
# EUC-KR pages routinely contain CP949-only characters; CP949 is the safe superset.
_CHARSET_ALIASES = {"euc-kr": "cp949", "euc_kr": "cp949", "ks_c_5601-1987": "cp949"}


@dataclass(frozen=True)
class RawFetchOutcome:
    result: RawFetchResult
    html: str | None


async def fetch_raw(
    url: str, config: FetchConfig, *, client: httpx.AsyncClient | None = None
) -> RawFetchOutcome:
    """Fetch `url` with the configured AI profile. Never raises for network errors."""
    if client is not None:
        return await _fetch(client, url, config)
    async with httpx.AsyncClient(
        follow_redirects=True, max_redirects=config.max_redirects, timeout=config.timeout_s
    ) as owned_client:
        return await _fetch(owned_client, url, config)


async def _fetch(client: httpx.AsyncClient, url: str, config: FetchConfig) -> RawFetchOutcome:
    identity: dict[str, object] = {
        "requested_url": url,
        "profile": config.profile,
        "user_agent": config.user_agent,
    }
    headers = {"User-Agent": config.user_agent, "Accept": _ACCEPT}
    started = time.perf_counter()
    try:
        async with client.stream("GET", url, headers=headers, follow_redirects=True) as response:
            body, overflowed = await _read_limited(response, config.max_bytes)
    except httpx.TimeoutException as exc:
        message = f"시간 초과 ({config.timeout_s}초): {type(exc).__name__}"
        return _failure(identity, message, started)
    except httpx.HTTPError as exc:
        return _failure(identity, f"요청 실패: {type(exc).__name__}: {exc}", started)

    content_type = response.headers.get("content-type")
    html = _decode(body, response.charset_encoding) if _is_html(content_type) else None
    verdict = detect_block(response.status_code, response.headers, html or "")
    result = RawFetchResult.model_validate(
        {
            **identity,
            "final_url": str(response.url),
            "status_code": response.status_code,
            "content_type": content_type,
            "elapsed_ms": _elapsed_ms(started),
            "body_bytes": len(body),
            "blocked": verdict.blocked,
            "block_reason": verdict.reason,
            "error": _body_error(html, content_type, overflowed, config.max_bytes),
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


def _decode(body: bytes, header_charset: str | None) -> str:
    charset = header_charset or _sniff_meta_charset(body) or "utf-8"
    charset = _CHARSET_ALIASES.get(charset.lower(), charset)
    try:
        return body.decode(charset, errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


def _sniff_meta_charset(body: bytes) -> str | None:
    match = _META_CHARSET.search(body[:4096])
    return match.group(1).decode("ascii") if match else None


def _body_error(
    html: str | None, content_type: str | None, overflowed: bool, max_bytes: int
) -> str | None:
    if html is None:
        return f"HTML이 아닌 응답입니다 (content-type: {content_type})"
    if overflowed:
        return f"본문이 max_bytes({max_bytes})를 넘어 잘렸습니다"
    return None


def _failure(identity: dict[str, object], message: str, started: float) -> RawFetchOutcome:
    result = RawFetchResult.model_validate(
        {**identity, "elapsed_ms": _elapsed_ms(started), "error": message}
    )
    return RawFetchOutcome(result=result, html=None)


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
