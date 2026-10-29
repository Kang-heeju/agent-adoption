import pytest

from agent_adoption.collector import collect_page
from agent_adoption.config import CollectConfig
from agent_adoption.errors import InvalidUrlError

TABLE = {"shop.example.com": ["93.184.215.14"], "inside.example.com": ["192.168.0.10"]}
calls: list[str] = []


async def resolve(host: str) -> list[str]:
    calls.append(host)
    if host not in TABLE:
        raise OSError("no such host")
    return TABLE[host]


async def test_collect_refuses_a_host_that_resolves_inside(tmp_path) -> None:  # type: ignore[no-untyped-def]
    config = CollectConfig(out_dir=tmp_path, skip_render=True)
    with pytest.raises(InvalidUrlError, match=r"192\.168\.0\.10"):
        await collect_page("https://inside.example.com/p", config, guard=resolve)
    assert list(tmp_path.iterdir()) == []  # nothing fetched, nothing saved
