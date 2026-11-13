"""The HTTP client the collector fetches with as an AI agent (원본 GET, robots.txt·llms.txt).

Python's default TLS client hello (`ssl.create_default_context()`, which httpx uses)
is a well-known bot fingerprint: Cloudflare answered it with a 403 challenge page on
무신사 and 29CM, while ChatGPT and Claude read the same pages (11/13 check). Turning
on post-handshake authentication adds one TLS 1.3 extension, exactly what Python's
own `http.client` does, and the same request then gets the page. Certificates and
host names are still verified against certifi's roots, as httpx does by default.
"""

import ssl

import certifi
import httpx


def agent_ssl_context() -> ssl.SSLContext:
    context = ssl.create_default_context(cafile=certifi.where())
    context.post_handshake_auth = True
    return context


def new_agent_client(timeout_s: float) -> httpx.AsyncClient:
    """Redirects stay manual: every hop is validated before it is followed."""
    return httpx.AsyncClient(follow_redirects=False, timeout=timeout_s, verify=agent_ssl_context())
