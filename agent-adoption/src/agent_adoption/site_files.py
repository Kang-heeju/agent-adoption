"""robots.txt and llms.txt at the site root, fetched as the AI agent would.

Like the page fetch, failures are recorded in the result, never raised. Many
sites answer a missing file with their home page (200, HTML); that does not
count as having the file. The body decides, not the content type: plain robots.txt
served as text/html is still the file.
"""

import asyncio
import re
from dataclasses import dataclass, replace
from urllib.parse import urlsplit, urlunsplit

import httpx

from agent_adoption.agent_tls import new_agent_client
from agent_adoption.charsets import decode_text
from agent_adoption.config import FetchConfig
from agent_adoption.models import SiteFile
from agent_adoption.net_guard import Resolver
from agent_adoption.raw_fetch import FetchError, download

ROBOTS_TXT = "robots.txt"
LLMS_TXT = "llms.txt"
SITE_FILE_NAMES = (ROBOTS_TXT, LLMS_TXT)
# RFC 9309: crawlers must parse at least the first 500 KiB of robots.txt.
MAX_SITE_FILE_BYTES = 500 * 1024
_NOT_THERE = (404, 410)
_ACCEPT = "text/plain,text/markdown;q=0.9,*/*;q=0.1"
_FIRST_ERROR_STATUS = 400
_OK = 200
_HTML_DOCUMENT = re.compile(r"<(?:!doctype\s+html|html|head|body)[\s>]", re.IGNORECASE)
_HTML_SNIFF_CHARS = 1024


@dataclass(frozen=True)
class SiteFileOutcome:
    result: SiteFile
    text: str | None  # file content, only when found


def site_file_url(page_url: str, name: str) -> str:
    parts = urlsplit(page_url)
    return urlunsplit((parts.scheme, parts.netloc, f"/{name}", "", ""))


async def fetch_site_files(
    page_url: str,
    config: FetchConfig,
    *,
    allow_private: bool = False,
    guard: Resolver | None = None,
) -> dict[str, SiteFileOutcome]:
    """Fetch every site file of `page_url`'s site concurrently, keyed by file name."""
    async with new_agent_client(config.timeout_s) as client:
        outcomes = await asyncio.gather(
            *(
                fetch_site_file(
                    page_url, name, config, client=client, allow_private=allow_private, guard=guard
                )
                for name in SITE_FILE_NAMES
            )
        )
    return dict(zip(SITE_FILE_NAMES, outcomes, strict=True))


async def fetch_site_file(
    page_url: str,
    name: str,
    config: FetchConfig,
    *,
    client: httpx.AsyncClient,
    allow_private: bool = False,
    guard: Resolver | None = None,
) -> SiteFileOutcome:
    url = site_file_url(page_url, name)
    limited = replace(config, max_bytes=min(config.max_bytes, MAX_SITE_FILE_BYTES))
    try:
        fetched = await download(
            client, url, limited, allow_private=allow_private, accept=_ACCEPT, guard=guard
        )
    except FetchError as exc:
        return SiteFileOutcome(SiteFile(url=url, error=str(exc)), None)
    response = fetched.response
    text = decode_text(fetched.body, response.charset_encoding)
    if fetched.overflowed:  # a cut "Disallow: /admin/" must not read as "Disallow: /"
        text = text[: text.rfind("\n") + 1]
    found = response.status_code == _OK and not _is_html_page(text)
    result = SiteFile(
        url=url,
        status_code=response.status_code,
        content_type=response.headers.get("content-type"),
        found=found,
        truncated=fetched.overflowed,
        error=_status_error(response.status_code),
    )
    return SiteFileOutcome(result, text if found else None)


def _is_html_page(text: str) -> bool:
    return _HTML_DOCUMENT.search(text[:_HTML_SNIFF_CHARS]) is not None


def _status_error(status_code: int) -> str | None:
    if status_code < _FIRST_ERROR_STATUS or status_code in _NOT_THERE:
        return None
    return f"HTTP {status_code} 응답"
