import pytest

from agent_adoption.collector import collect_page
from agent_adoption.config import CollectConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.renderer import allowed_request

TABLE = {"shop.example.com": ["93.184.215.14"], "inside.example.com": ["192.168.0.10"]}
calls: list[str] = []


async def resolve(host: str) -> list[str]:
    calls.append(host)
    if host not in TABLE:
        raise OSError("no such host")
    return TABLE[host]


async def test_browser_requests_to_internal_hosts_are_blocked_and_cached() -> None:
    verdicts: dict[str, bool] = {}
    calls.clear()
    assert await allowed_request("https://shop.example.com/a.js", resolve, verdicts)
    assert await allowed_request("https://shop.example.com/b.png", resolve, verdicts)
    assert not await allowed_request("http://inside.example.com/admin", resolve, verdicts)
    assert not await allowed_request("http://gone.example.com/x", resolve, verdicts)
    assert calls == ["shop.example.com", "inside.example.com", "gone.example.com"]
    assert await allowed_request("data:image/png;base64,AAAA", resolve, verdicts)
    assert not await allowed_request("file:///etc/passwd", resolve, verdicts)


async def test_collect_refuses_a_host_that_resolves_inside(tmp_path) -> None:  # type: ignore[no-untyped-def]
    config = CollectConfig(out_dir=tmp_path, skip_render=True)
    with pytest.raises(InvalidUrlError, match=r"192\.168\.0\.10"):
        await collect_page("https://inside.example.com/p", config, guard=resolve)
    assert list(tmp_path.iterdir()) == []  # nothing fetched, nothing saved
