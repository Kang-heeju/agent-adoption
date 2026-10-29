"""URL validation and naming helpers.

Every URL that comes from a user goes through `validate_url` before we fetch it.
Besides basic shape checks, it refuses loopback/private hosts so that a future
web service cannot be abused to reach internal addresses (SSRF). This only reads
the literal host; redirects are validated hop by hop by the raw fetch, and for
URLs from the web (the API) `net_guard` also checks what each host resolves to.
"""

import hashlib
import ipaddress
import re
import socket
from urllib.parse import urlsplit, urlunsplit

from agent_adoption.errors import InvalidUrlError

MAX_URL_LENGTH = 2048
_ALLOWED_SCHEMES = frozenset({"http", "https"})
_UNSAFE_KEY_CHARS = re.compile(r"[^A-Za-z0-9._-]")


def validate_url(url: str, *, allow_private: bool = False) -> str:
    """Return a normalized http(s) URL or raise `InvalidUrlError`.

    Normalization lowercases scheme and host and drops user info. The fragment is
    kept: the HTTP request never carries it, but hash-routed SPAs need it in the
    browser, and `/#/product/1` and `/#/product/2` are different pages.
    """
    candidate = url.strip()
    if not candidate:
        raise InvalidUrlError("URL이 비어 있습니다.")
    if len(candidate) > MAX_URL_LENGTH:
        raise InvalidUrlError(f"URL이 너무 깁니다 (최대 {MAX_URL_LENGTH}자).")

    try:
        parts = urlsplit(candidate)
        port = parts.port
    except ValueError:
        raise InvalidUrlError(
            "URL 형식이 올바르지 않습니다 (포트 번호나 IPv6 주소 확인)."
        ) from None
    scheme = parts.scheme.lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise InvalidUrlError("http 또는 https로 시작하는 URL만 분석할 수 있습니다.")

    host = (parts.hostname or "").lower()
    if not host:
        raise InvalidUrlError("URL에 호스트(도메인)가 없습니다.")
    if not allow_private and _is_private_host(host):
        raise InvalidUrlError("내부망·로컬 주소는 분석할 수 없습니다.")

    netloc = f"{host}:{port}" if port else host
    if ":" in host:  # IPv6 literal needs brackets back
        netloc = f"[{host}]:{port}" if port else f"[{host}]"
    return urlunsplit((scheme, netloc, parts.path, parts.query, parts.fragment))


def _is_private_host(host: str) -> bool:
    if host == "localhost" or host.endswith(".localhost"):
        return True
    address = _ip_literal(host)
    if address is None:
        return False  # a domain name; resolution is not checked here
    return not address.is_global


def _ip_literal(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        pass
    # Shorthand forms such as `127.1`, `2130706433` or `0x7f.1` are not valid for
    # `ip_address`, but resolvers still connect to the IPv4 address they encode.
    try:
        return ipaddress.IPv4Address(socket.inet_aton(host))
    except OSError:
        return None


def snapshot_key(url: str) -> str:
    """Filesystem-safe, stable key for a URL: `<host>-<10 hex chars of sha1>`."""
    host = urlsplit(url).hostname or "unknown"
    digest = hashlib.sha1(url.encode("utf-8"), usedforsecurity=False).hexdigest()[:10]
    return f"{_UNSAFE_KEY_CHARS.sub('_', host)}-{digest}"
