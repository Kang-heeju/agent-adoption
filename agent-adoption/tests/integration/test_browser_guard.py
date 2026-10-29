"""The browser behind the guard proxy: every connection it makes is checked,
including redirect hops, WebSockets and requests from scripts, which Playwright's
request routing never sees."""

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import ClassVar

import pytest

from agent_adoption import net_guard
from agent_adoption.config import RenderConfig
from agent_adoption.renderer import render_page

pytestmark = pytest.mark.integration
FAST = RenderConfig(timeout_s=20, max_scroll_steps=2, scroll_pause_ms=50, bottom_wait_ms=100)
# "localhost" is the internal host: unguarded, Chromium reaches it (and skips any
# proxy for it by default), so a request that slips past the guard shows in `hits`.
TABLE = {"shop.test": ["127.0.0.1"], "localhost": ["10.0.0.1"]}


async def resolve(host: str) -> list[str]:
    if host not in TABLE:
        raise OSError("no such host")
    return TABLE[host]


class _Recorder(BaseHTTPRequestHandler):
    hits: ClassVar[list[str]] = []

    def log_message(self, format: str, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        self.hits.append(self.path)
        port = self.server.server_address[1]
        if self.path == "/":
            inside = f"localhost:{port}"
            body = f"""<html><body><p>판매가 16,990원</p>
<img src="/redirect"><img src="/pixel.png">
<script>
fetch("http://{inside}/from-script").catch(() => {{}});
try {{ new WebSocket("ws://{inside}/socket"); }} catch (e) {{}}
</script></body></html>"""
            self._send(200, body.encode(), "text/html; charset=utf-8")
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{port}/after-redirect")
            self.end_headers()
        else:
            self._send(200, b"x", "image/png")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def shop() -> Iterator[tuple[int, list[str]]]:
    hits: ClassVar[list[str]] = []
    handler = type("Handler", (_Recorder,), {"hits": hits})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1], hits
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def loopback_counts_as_public(monkeypatch: pytest.MonkeyPatch) -> None:
    # The test server lives on 127.0.0.1; let it stand in for a public shop.
    is_public = net_guard._is_public
    monkeypatch.setattr(net_guard, "_is_public", lambda a: a == "127.0.0.1" or is_public(a))


@pytest.mark.usefixtures("loopback_counts_as_public")
async def test_internal_hosts_are_unreachable_however_the_page_asks(
    shop: tuple[int, list[str]],
) -> None:
    port, hits = shop
    outcome = await render_page(f"http://shop.test:{port}/", FAST, guard=resolve)
    assert outcome.result.error is None
    assert "16,990원" in (outcome.text or "")
    assert "/pixel.png" in hits  # public subresources still load
    assert "/redirect" in hits
    assert not {"/after-redirect", "/from-script", "/socket"} & set(hits)


@pytest.mark.usefixtures("loopback_counts_as_public")
async def test_a_page_on_an_internal_host_is_not_rendered(shop: tuple[int, list[str]]) -> None:
    port, hits = shop
    outcome = await render_page(f"http://localhost:{port}/", FAST, guard=resolve)
    assert hits == []
    assert outcome.result.error is not None or outcome.result.status_code == 403
