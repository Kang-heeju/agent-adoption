import pytest

from agent_adoption.errors import InvalidUrlError
from agent_adoption.urls import snapshot_key, validate_url


class TestValidateUrl:
    def test_accepts_https_and_normalizes_scheme_and_host(self) -> None:
        assert (
            validate_url("  HTTPS://Shop.Example.COM/goods/1?id=3  ")
            == "https://shop.example.com/goods/1?id=3"
        )

    def test_drops_fragment_because_servers_never_see_it(self) -> None:
        assert validate_url("https://example.com/p#detail") == "https://example.com/p"

    def test_keeps_explicit_port(self) -> None:
        assert validate_url("http://example.com:8080/p") == "http://example.com:8080/p"

    @pytest.mark.parametrize(
        "url",
        [
            "",
            "   ",
            "example.com/goods/1",
            "ftp://example.com/file",
            "file:///etc/passwd",
            "javascript:alert(1)",
            "https://",
            "https:///path-only",
        ],
    )
    def test_rejects_non_http_or_hostless_urls(self, url: str) -> None:
        with pytest.raises(InvalidUrlError):
            validate_url(url)

    def test_rejects_overly_long_urls(self) -> None:
        with pytest.raises(InvalidUrlError):
            validate_url("https://example.com/" + "a" * 3000)

    @pytest.mark.parametrize(
        "url",
        [
            "http://localhost/admin",
            "http://api.localhost/x",
            "http://127.0.0.1:8000/",
            "http://10.0.0.5/",
            "http://192.168.0.1/",
            "http://172.16.3.4/",
            "http://169.254.169.254/latest/meta-data/",
            "http://[::1]/",
            "http://0.0.0.0/",
        ],
    )
    def test_rejects_private_and_loopback_hosts_by_default(self, url: str) -> None:
        with pytest.raises(InvalidUrlError):
            validate_url(url)

    def test_allows_private_hosts_when_explicitly_enabled(self) -> None:
        assert (
            validate_url("http://127.0.0.1:8765/page", allow_private=True)
            == "http://127.0.0.1:8765/page"
        )

    def test_error_message_explains_the_problem(self) -> None:
        with pytest.raises(InvalidUrlError, match="http 또는 https"):
            validate_url("ftp://example.com")


class TestSnapshotKey:
    def test_is_stable_for_the_same_url(self) -> None:
        url = "https://shop.example.com/goods/1?id=3"
        assert snapshot_key(url) == snapshot_key(url)

    def test_differs_for_different_urls_on_the_same_host(self) -> None:
        assert snapshot_key("https://a.com/1") != snapshot_key("https://a.com/2")

    def test_starts_with_host_and_is_filesystem_safe(self) -> None:
        key = snapshot_key("https://www.shop.co.kr:8443/goods?id=1&x=<y>")
        assert key.startswith("www.shop.co.kr-")
        assert all(c.isalnum() or c in "-._" for c in key)
