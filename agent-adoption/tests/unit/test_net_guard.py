import gzip
import zlib
from collections.abc import AsyncIterator

import httpx
import pytest

from agent_adoption.config import FetchConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.net_guard import ensure_public_url, public_addresses
from agent_adoption.raw_fetch import fetch_raw
from agent_adoption.site_files import fetch_site_files

PAGE = "<html><body><p>판매가 16,990원</p></body></html>"


def resolver(table: dict[str, list[str]]):  # type: ignore[no-untyped-def]
    async def resolve(host: str) -> list[str]:
        if host not in table:
            raise OSError("no such host")
        return table[host]

    return resolve


PUBLIC = resolver(
    {
        "shop.example.com": ["93.184.215.14", "2606:2800:21f:cb07:6820:80da:af6b:8b2c"],
        "inside.example.com": ["93.184.215.14", "10.0.0.5"],
        "mapped.example.com": ["::ffff:127.0.0.1"],
        "empty.example.com": [],
    }
)


async def test_every_resolved_address_must_be_public() -> None:
    await ensure_public_url("https://shop.example.com/p", PUBLIC)
    assert await public_addresses("shop.example.com", PUBLIC) == [
        "93.184.215.14",
        "2606:2800:21f:cb07:6820:80da:af6b:8b2c",
    ]
    with pytest.raises(InvalidUrlError, match=r"10\.0\.0\.5"):
        await ensure_public_url("https://inside.example.com/p", PUBLIC)
    with pytest.raises(InvalidUrlError, match="내부망"):
        await ensure_public_url("https://mapped.example.com/", PUBLIC)
    with pytest.raises(InvalidUrlError, match="찾지 못했습니다"):
        await ensure_public_url("https://nowhere.example.com/", PUBLIC)
    with pytest.raises(InvalidUrlError, match="찾지 못했습니다"):
        await ensure_public_url("https://empty.example.com/", PUBLIC)
    with pytest.raises(InvalidUrlError, match="호스트"):
        await ensure_public_url("file:///etc/passwd", PUBLIC)


async def test_raw_fetch_checks_every_hop_when_guarded() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(302, headers={"location": "https://inside.example.com/admin"})
        return httpx.Response(200, html=PAGE)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        ok = await fetch_raw(
            "https://shop.example.com/p", FetchConfig(), client=client, guard=PUBLIC
        )
        hop = await fetch_raw(
            "https://shop.example.com/old", FetchConfig(), client=client, guard=PUBLIC
        )
    assert ok.result.error is None and ok.html == PAGE
    assert hop.html is None and "10.0.0.5" in (hop.result.error or "")


async def test_site_files_are_guarded_too() -> None:
    outcomes = await fetch_site_files("https://inside.example.com/p", FetchConfig(), guard=PUBLIC)
    assert all("내부망" in (outcome.result.error or "") for outcome in outcomes.values())


class _Chunks(httpx.AsyncByteStream):
    """A streamed body that has not been read yet, like a real network response."""

    def __init__(self, *chunks: bytes) -> None:
        self._chunks = chunks

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for chunk in self._chunks:
            yield chunk


async def fetch_streamed(body: bytes, encoding: str, max_bytes: int = 1000):  # type: ignore[no-untyped-def]
    def handle(request: httpx.Request) -> httpx.Response:
        headers = {"content-type": "text/html; charset=utf-8", "content-encoding": encoding}
        return httpx.Response(200, headers=headers, stream=_Chunks(body[:10], body[10:]))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        return await fetch_raw(
            "https://shop.example.com/p", FetchConfig(max_bytes=max_bytes), client=client
        )


async def test_compressed_bodies_are_inflated_within_the_limit() -> None:
    small = await fetch_streamed(gzip.compress(PAGE.encode()), "gzip")
    assert small.html == PAGE and small.result.error is None
    deflated = await fetch_streamed(zlib.compress(PAGE.encode()), "deflate")
    assert deflated.html == PAGE
    headerless = zlib.compressobj(wbits=-zlib.MAX_WBITS)  # raw DEFLATE, as some servers send
    raw = headerless.compress(PAGE.encode()) + headerless.flush()
    assert (await fetch_streamed(raw, "deflate")).html == PAGE

    bomb = gzip.compress(b"<html>" + b"A" * 5_000_000)  # ~5 KB that inflates to 5 MB
    outcome = await fetch_streamed(bomb, "gzip", max_bytes=1000)
    assert outcome.result.body_bytes == 1000 and "max_bytes" in (outcome.result.error or "")


async def test_unknown_or_broken_compression_is_an_error() -> None:
    unknown = await fetch_streamed(b"xx", "br")
    assert "지원하지 않는 압축" in (unknown.result.error or "")
    broken = await fetch_streamed(b"not gzip at all, really", "gzip")
    assert "압축 해제 실패" in (broken.result.error or "")
    plain = await fetch_streamed(PAGE.encode(), "identity")
    assert plain.html == PAGE
