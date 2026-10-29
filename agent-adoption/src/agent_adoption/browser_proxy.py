"""A local proxy the guarded browser must go through (week 5, SSRF).

Playwright's request routing misses redirect hops, WebSockets and service
workers, so a page could still point the browser at our network. Instead the
browser sends every connection to this proxy, which resolves the host itself,
refuses unless every address is public, and connects to an address it checked
(so a DNS answer that changes between check and connect cannot slip through).

CONNECT host:port (HTTPS, WSS) is tunneled as is. A plain-HTTP request is
forwarded with `Connection: close`, one request per connection, so a reused
connection can never carry a request to a second, unchecked host.
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from urllib.parse import urlsplit

from agent_adoption.errors import InvalidUrlError
from agent_adoption.net_guard import Resolver, public_addresses

_MAX_HEAD_BYTES = 64 * 1024
_CONNECT_TIMEOUT_S = 10.0
_CHUNK = 64 * 1024
_HOP_HEADERS = (b"connection", b"proxy-connection", b"keep-alive", b"proxy-authorization")


@contextlib.asynccontextmanager
async def guard_proxy(resolver: Resolver) -> AsyncIterator[str]:
    """Run the proxy for the duration of the block; yields its address (host:port)."""
    handlers: set[asyncio.Task[None]] = set()

    async def accept(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        if task is not None:
            handlers.add(task)
        try:
            await _serve(reader, writer, resolver)
        finally:
            handlers.discard(task)
            writer.close()

    server = await asyncio.start_server(accept, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        yield f"127.0.0.1:{port}"
    finally:
        server.close()
        for task in list(handlers):
            task.cancel()
        await asyncio.gather(*handlers, return_exceptions=True)


async def _serve(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, resolver: Resolver
) -> None:
    try:
        head = await reader.readuntil(b"\r\n\r\n")
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
        return
    if len(head) > _MAX_HEAD_BYTES:
        return await _refuse(writer, 431)
    request_line, _, headers = head.partition(b"\r\n")
    parts = request_line.split(b" ")
    if len(parts) != 3:
        return await _refuse(writer, 400)
    method, target, version = parts
    if method == b"CONNECT":
        host, port = _authority(target.decode("latin-1"))
        first = b""
    else:
        host, port, first = _absolute(target.decode("latin-1"), method, version, headers)
    upstream = await _open(host, port, resolver)
    if upstream is None:
        return await _refuse(writer, 403)
    up_reader, up_writer = upstream
    try:
        if method == b"CONNECT":
            writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        else:
            up_writer.write(first)
        await _pipe_both(reader, writer, up_reader, up_writer)
    finally:
        up_writer.close()


def _authority(target: str) -> tuple[str, str]:
    host, _, port = target.rpartition(":")
    return host.strip("[]"), port


def _absolute(target: str, method: bytes, version: bytes, headers: bytes) -> tuple[str, str, bytes]:
    """Host, port and the request rewritten for the origin server."""
    parts = urlsplit(target)
    if parts.scheme != "http" or not parts.hostname:
        return "", "", b""
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    kept = [
        line
        for line in headers.split(b"\r\n")
        if line and line.split(b":", 1)[0].strip().lower() not in _HOP_HEADERS
    ]
    rewritten = b"\r\n".join(
        [method + b" " + path.encode("latin-1") + b" " + version, *kept, b"Connection: close"]
    )
    return parts.hostname, str(parts.port or 80), rewritten + b"\r\n\r\n"


async def _open(
    host: str, port: str, resolver: Resolver
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter] | None:
    if not host or not port.isdigit():
        return None
    try:
        addresses = await public_addresses(host, resolver)
        async with asyncio.timeout(_CONNECT_TIMEOUT_S):
            return await asyncio.open_connection(addresses[0], int(port))
    except (InvalidUrlError, OSError, TimeoutError):
        return None


async def _refuse(writer: asyncio.StreamWriter, status: int) -> None:
    writer.write(f"HTTP/1.1 {status} Refused\r\nContent-Length: 0\r\n\r\n".encode())
    with contextlib.suppress(ConnectionError):
        await writer.drain()


async def _pipe_both(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    up_reader: asyncio.StreamReader,
    up_writer: asyncio.StreamWriter,
) -> None:
    await asyncio.gather(_pipe(reader, up_writer), _pipe(up_reader, writer))


async def _pipe(source: asyncio.StreamReader, sink: asyncio.StreamWriter) -> None:
    try:
        while chunk := await source.read(_CHUNK):
            sink.write(chunk)
            await sink.drain()
    except ConnectionError:
        pass
    finally:
        with contextlib.suppress(OSError, RuntimeError):
            sink.write_eof()
