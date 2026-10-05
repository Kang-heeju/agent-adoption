from dataclasses import replace
from pathlib import Path

import pytest
from playwright.async_api import Browser, BrowserType
from playwright.async_api import Error as PlaywrightError

from agent_adoption.collector import collect_many, collect_page
from agent_adoption.config import CollectConfig, RenderConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.store import load_snapshot

pytestmark = pytest.mark.integration

FAST_RENDER = RenderConfig(settle_ms=100, scroll_pause_ms=50, timeout_s=15)


def config_for(tmp_path: Path) -> CollectConfig:
    return CollectConfig(render=FAST_RENDER, out_dir=tmp_path, allow_private=True)


async def test_collects_raw_rendered_screenshot_and_webfetch_view(
    fixture_server: str, tmp_path: Path
) -> None:
    page = await collect_page(f"{fixture_server}/product_js_price.html", config_for(tmp_path))
    snapshot = page.snapshot

    assert snapshot.raw.status_code == 200
    assert snapshot.rendered is not None and snapshot.rendered.error is None
    assert snapshot.webfetch is not None and snapshot.webfetch.error is None
    for name in ("raw.html", "rendered.html", "rendered.txt", "screenshot.jpg", "webfetch.md"):
        assert (page.directory / name).exists(), name

    # The core premise, end to end: the price is visible to humans but not to the agent.
    rendered_text = (page.directory / "rendered.txt").read_text(encoding="utf-8")
    agent_view = (page.directory / "webfetch.md").read_text(encoding="utf-8")
    assert "129,000원" in rendered_text
    assert "129,000원" not in agent_view

    assert load_snapshot(page.directory) == snapshot


async def test_skip_render_collects_only_what_the_agent_sees(
    fixture_server: str, tmp_path: Path
) -> None:
    config = replace(config_for(tmp_path), skip_render=True)
    page = await collect_page(f"{fixture_server}/product_static.html", config)
    assert page.snapshot.rendered is None
    assert page.snapshot.webfetch is not None
    assert not (page.directory / "screenshot.jpg").exists()


async def test_failed_fetch_still_produces_a_snapshot(fixture_server: str, tmp_path: Path) -> None:
    page = await collect_page(f"{fixture_server}/missing.html", config_for(tmp_path))
    assert page.snapshot.raw.status_code == 404
    assert (page.directory / "snapshot.json").exists()


async def test_rejects_invalid_urls_before_any_request(tmp_path: Path) -> None:
    with pytest.raises(InvalidUrlError):
        await collect_page("ftp://example.com/x", config_for(tmp_path))


async def test_rejects_private_hosts_unless_allowed(fixture_server: str, tmp_path: Path) -> None:
    config = replace(config_for(tmp_path), allow_private=False)
    with pytest.raises(InvalidUrlError):
        await collect_page(f"{fixture_server}/product_static.html", config)


async def test_collect_many_shares_one_browser_and_reports_bad_urls(
    fixture_server: str, tmp_path: Path
) -> None:
    urls = [
        f"{fixture_server}/product_static.html",
        "not-a-url",
        f"{fixture_server}/spa_shell.html",
    ]
    results = await collect_many(urls, config_for(tmp_path))

    assert [r.url for r in results] == urls
    assert results[1].page is None and results[1].error is not None
    spa = results[2].page
    assert spa is not None and spa.snapshot.rendered is not None
    assert spa.snapshot.rendered.text_chars > 0


async def test_browser_launch_failure_still_collects_what_the_agent_sees(
    fixture_server: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail_launch(self: BrowserType, **kwargs: object) -> Browser:
        raise PlaywrightError("Executable doesn't exist")

    monkeypatch.setattr(BrowserType, "launch", fail_launch)
    (result,) = await collect_many([f"{fixture_server}/product_static.html"], config_for(tmp_path))

    assert result.page is not None
    snapshot = result.page.snapshot
    assert snapshot.raw.status_code == 200
    assert snapshot.webfetch is not None and snapshot.webfetch.error is None
    assert snapshot.rendered is not None
    assert snapshot.rendered.error is not None
    assert snapshot.rendered.error.startswith("브라우저 실행 실패")
