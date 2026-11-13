import ssl

import httpx
import pytest

from agent_adoption import raw_fetch, site_files
from agent_adoption.agent_tls import agent_ssl_context, new_agent_client
from agent_adoption.config import FetchConfig

PAGE = "<html><head><title>상품</title></head><body>89,000원</body></html>"


def test_context_sends_post_handshake_auth_like_http_client() -> None:
    # Without this TLS 1.3 extension Cloudflare answered 무신사·29CM with 403 (11/13).
    assert agent_ssl_context().post_handshake_auth is True


def test_context_still_verifies_certificates_and_hostnames() -> None:
    context = agent_ssl_context()
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True


async def test_agent_client_uses_the_agent_context_and_no_auto_redirects() -> None:
    async with new_agent_client(5.0) as client:
        pool_context = client._transport._pool._ssl_context  # type: ignore[attr-defined]
        assert pool_context.post_handshake_auth is True
        assert client.follow_redirects is False
        assert client.timeout.read == 5.0


def _mock_client(seen: list[str]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, headers={"content-type": "text/html"}, text=PAGE)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_raw_fetch_builds_its_client_with_the_agent_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[str] = []
    monkeypatch.setattr(raw_fetch, "new_agent_client", lambda timeout_s: _mock_client(seen))
    outcome = await raw_fetch.fetch_raw("https://shop.example.com/p/1", FetchConfig())
    assert outcome.html == PAGE
    assert seen == ["https://shop.example.com/p/1"]


async def test_site_files_build_their_client_with_the_agent_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[str] = []
    monkeypatch.setattr(site_files, "new_agent_client", lambda timeout_s: _mock_client(seen))
    await site_files.fetch_site_files("https://shop.example.com/p/1", FetchConfig())
    assert sorted(seen) == [
        "https://shop.example.com/llms.txt",
        "https://shop.example.com/robots.txt",
    ]
