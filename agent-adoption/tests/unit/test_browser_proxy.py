import asyncio
from collections.abc import AsyncIterator

import pytest

from agent_adoption import net_guard
from agent_adoption.browser_proxy import guard_proxy

TABLE = {"shop.test": ["127.0.0.1"], "inside.test": ["10.0.0.1"]}


async def resolve(host: str) -> list[str]:
    if host not in TABLE:
        raise OSError("no such host")
    return TABLE[host]


@pytest.fixture(autouse=True)
def loopback_counts_as_public(monkeypatch: pytest.MonkeyPatch) -> None:
    is_public = net_guard._is_public
    monkeypatch.setattr(net_guard, "_is_public", lambda a: a == "127.0.0.1" or is_public(a))


@pytest.fixture
async def origin() -> AsyncIterator[tuple[int, list[bytes]]]:
    """A tiny HTTP server that records each request head and answers 'ok'."""
    heads: list[bytes] = []

    async def answer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        heads.append(await reader.readuntil(b"\r\n\r\n"))
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(answer, "127.0.0.1", 0)
    yield server.sockets[0].getsockname()[1], heads
    server.close()


async def exchange(proxy: str, data: bytes) -> bytes:
    host, port = proxy.split(":")
    reader, writer = await asyncio.open_connection(host, int(port))
    writer.write(data)
    await writer.drain()
    reply = await asyncio.wait_for(reader.read(), timeout=5)
    writer.close()
    return reply


async def test_plain_http_is_forwarded_one_request_per_connection(
    origin: tuple[int, list[bytes]],
) -> None:
    port, heads = origin
    async with guard_proxy(resolve) as proxy:
        request = (
            f"GET http://shop.test:{port}/p?a=1 HTTP/1.1\r\nHost: shop.test:{port}\r\n"
            "Proxy-Connection: keep-alive\r\n\r\n"
        )
        reply = await exchange(proxy, request.encode())
    assert reply.startswith(b"HTTP/1.1 200") and reply.endswith(b"ok")
    head = heads[0].decode()
    assert head.startswith("GET /p?a=1 HTTP/1.1\r\n")
    assert "Connection: close" in head and "Proxy-Connection" not in head


async def test_connect_tunnels_to_a_public_host(origin: tuple[int, list[bytes]]) -> None:
    port, heads = origin
    async with guard_proxy(resolve) as proxy:
        host, proxy_port = proxy.split(":")
        reader, writer = await asyncio.open_connection(host, int(proxy_port))
        writer.write(f"CONNECT shop.test:{port} HTTP/1.1\r\n\r\n".encode())
        established = await reader.readuntil(b"\r\n\r\n")
        writer.write(b"GET /tunneled HTTP/1.1\r\nHost: shop.test\r\n\r\n")
        reply = await asyncio.wait_for(reader.read(), timeout=5)
        writer.close()
    assert established.startswith(b"HTTP/1.1 200")
    assert reply.endswith(b"ok") and heads[0].startswith(b"GET /tunneled ")


@pytest.mark.parametrize(
    "request_head",
    [
        "CONNECT inside.test:443 HTTP/1.1\r\n\r\n",
        "GET http://inside.test/admin HTTP/1.1\r\n\r\n",
        "CONNECT nowhere.test:443 HTTP/1.1\r\n\r\n",
        "GET ftp://shop.test/x HTTP/1.1\r\n\r\n",
        "CONNECT shop.test:https HTTP/1.1\r\n\r\n",
        "GARBAGE\r\n\r\n",
    ],
)
async def test_refuses_internal_unknown_and_malformed_targets(request_head: str) -> None:
    async with guard_proxy(resolve) as proxy:
        reply = await exchange(proxy, request_head.encode())
    assert reply.split(b" ")[1] in (b"400", b"403")


async def test_closing_the_proxy_ends_open_tunnels(origin: tuple[int, list[bytes]]) -> None:
    port, _ = origin
    async with guard_proxy(resolve) as proxy:
        host, proxy_port = proxy.split(":")
        reader, writer = await asyncio.open_connection(host, int(proxy_port))
        writer.write(f"CONNECT shop.test:{port} HTTP/1.1\r\n\r\n".encode())
        await reader.readuntil(b"\r\n\r\n")
    assert await asyncio.wait_for(reader.read(), timeout=5) == b""  # tunnel closed, no hang
    writer.close()
