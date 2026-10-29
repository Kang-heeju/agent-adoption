"""Internal-network guard for URLs that come from the web (week 5, SSRF).

`validate_url` only reads the URL's text: a public-looking name such as
`internal.example.com` may still resolve to 10.0.0.5. Before every request we
make (each redirect hop of the raw GET, robots.txt/llms.txt, and every request
the browser makes while rendering) the host is resolved and every address it
resolves to must be public.

The check and the connection resolve separately, so a DNS server that answers
differently within milliseconds (rebinding) can still slip through. Closing that
needs connections pinned to the checked address; documented as a known limit.
"""

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from agent_adoption.errors import InvalidUrlError

Resolver = Callable[[str], Awaitable[list[str]]]
_DNS_TIMEOUT_S = 5.0


async def system_resolver(host: str) -> list[str]:
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


async def ensure_public_url(url: str, resolver: Resolver = system_resolver) -> None:
    """Raise `InvalidUrlError` unless every address `url`'s host resolves to is public."""
    host = (urlsplit(url).hostname or "").strip("[]")
    if not host:
        raise InvalidUrlError("URL에 호스트(도메인)가 없습니다.")
    try:
        async with asyncio.timeout(_DNS_TIMEOUT_S):
            addresses = await resolver(host)
    except (OSError, TimeoutError):
        raise InvalidUrlError(f"호스트 주소를 찾지 못했습니다: {host}") from None
    if not addresses:
        raise InvalidUrlError(f"호스트 주소를 찾지 못했습니다: {host}")
    private = [address for address in addresses if not _is_public(address)]
    if private:
        raise InvalidUrlError(f"내부망 주소로 연결되는 호스트입니다: {host} → {private[0]}")


def _is_public(address: str) -> bool:
    try:
        parsed = ipaddress.ip_address(address.split("%")[0])  # drop an IPv6 zone id
    except ValueError:
        return False
    mapped = getattr(parsed, "ipv4_mapped", None)
    return (mapped or parsed).is_global
