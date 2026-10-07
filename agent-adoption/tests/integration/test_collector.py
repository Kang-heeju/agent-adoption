from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from playwright.async_api import Browser, BrowserType
from playwright.async_api import Error as PlaywrightError

from agent_adoption import collector
from agent_adoption.collector import collect_many, collect_page
from agent_adoption.config import CollectConfig, RenderConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.raw_fetch import RawFetchOutcome, fetch_raw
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


async def test_collects_robots_txt_and_records_a_missing_llms_txt(
    fixture_server: str, tmp_path: Path
) -> None:
    config = replace(config_for(tmp_path), skip_render=True)
    page = await collect_page(f"{fixture_server}/product_static.html", config)
    robots, llms = page.snapshot.robots_txt, page.snapshot.llms_txt

    assert robots is not None and robots.found and robots.file == "robots.txt"
    assert robots.url == f"{fixture_server}/robots.txt"
    assert "GPTBot" in (page.directory / "robots.txt").read_text(encoding="utf-8")
    assert llms is not None and not llms.found and llms.status_code == 404
    assert llms.error is None and llms.file is None
    assert not (page.directory / "llms.txt").exists()


async def test_site_files_come_from_the_host_the_page_redirected_to(
    fixture_server: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """product.29cm.co.kr -> www.29cm.co.kr: robots.txt of the final host governs the page."""
    other_host = fixture_server.replace("127.0.0.1", "localhost")

    async def redirected_fetch(url: str, *args: Any, **kwargs: Any) -> RawFetchOutcome:
        outcome = await fetch_raw(url, *args, **kwargs)
        moved = outcome.result.updated(final_url=url.replace(fixture_server, other_host))
        return replace(outcome, result=moved)

    monkeypatch.setattr(collector, "fetch_raw", redirected_fetch)
    config = replace(config_for(tmp_path), skip_render=True)
    page = await collect_page(f"{fixture_server}/product_static.html", config)
    robots = page.snapshot.robots_txt

    assert robots is not None and robots.found
    assert robots.url == f"{other_host}/robots.txt"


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
        "https://shop.example.com:bad/item",
        f"{fixture_server}/spa_shell.html",
    ]
    results = await collect_many(urls, config_for(tmp_path))

    assert [r.url for r in results] == urls
    assert results[1].page is None and results[1].error is not None
    assert results[2].page is None and "형식" in (results[2].error or "")
    spa = results[3].page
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


async def test_conversion_failure_keeps_the_raw_page_and_records_the_error(
    fixture_server: str, tmp_path: Path
) -> None:
    config = replace(config_for(tmp_path), skip_render=True)
    page = await collect_page(f"{fixture_server}/deep_nesting.html", config)

    assert page.snapshot.raw.status_code == 200
    assert (page.directory / "raw.html").exists()
    assert page.snapshot.webfetch is not None
    assert "변환 실패" in (page.snapshot.webfetch.error or "")
    assert load_snapshot(page.directory) == page.snapshot


async def test_a_browser_dying_mid_batch_does_not_stop_the_batch(
    fixture_server: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def dead_browser(self: Browser, **kwargs: object) -> object:
        raise PlaywrightError("Target page, context or browser has been closed")

    monkeypatch.setattr(Browser, "new_context", dead_browser)
    urls = [f"{fixture_server}/product_static.html", f"{fixture_server}/spa_shell.html"]
    results = await collect_many(urls, config_for(tmp_path))

    for result in results:
        assert result.page is not None
        snapshot = result.page.snapshot
        assert snapshot.raw.status_code == 200
        assert snapshot.rendered is not None
        assert "렌더링 실패" in (snapshot.rendered.error or "")


async def test_playwright_failing_to_start_falls_back_to_per_page_browsers(
    fixture_server: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class BrokenPlaywright:
        async def start(self) -> object:
            raise PlaywrightError("driver failed to start")

    monkeypatch.setattr("agent_adoption.collector.async_playwright", BrokenPlaywright)
    (result,) = await collect_many([f"{fixture_server}/spa_shell.html"], config_for(tmp_path))

    assert result.page is not None
    rendered = result.page.snapshot.rendered
    assert rendered is not None and rendered.error is None
    assert rendered.text_chars > 0
