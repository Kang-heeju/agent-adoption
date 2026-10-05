import socket
import time
from dataclasses import replace

import pytest
from playwright.async_api import async_playwright

from agent_adoption.config import RenderConfig
from agent_adoption.renderer import render_page

pytestmark = pytest.mark.integration

FAST = RenderConfig(settle_ms=100, scroll_pause_ms=50, timeout_s=15)
JPEG_MAGIC = b"\xff\xd8"


async def test_renders_text_inserted_by_javascript(fixture_server: str) -> None:
    outcome = await render_page(f"{fixture_server}/product_js_price.html", FAST)

    assert outcome.result.error is None
    assert outcome.result.status_code == 200
    assert outcome.result.title == "에어핏 무선이어폰 AF-10 | 테스트몰"
    assert outcome.html is not None and "129,000원" in outcome.html
    assert outcome.text is not None and "129,000원" in outcome.text
    assert outcome.result.text_chars == len(outcome.text)


async def test_takes_a_jpeg_screenshot(fixture_server: str) -> None:
    outcome = await render_page(f"{fixture_server}/product_static.html", FAST)
    assert outcome.screenshot is not None
    assert outcome.screenshot.startswith(JPEG_MAGIC)


async def test_scrolls_so_lazy_loaded_sections_appear(fixture_server: str) -> None:
    outcome = await render_page(f"{fixture_server}/lazy_content.html", FAST)
    assert outcome.text is not None and "LAZY-LOADED-SPEC" in outcome.text


async def test_records_http_status_of_missing_pages(fixture_server: str) -> None:
    outcome = await render_page(f"{fixture_server}/does-not-exist.html", FAST)
    assert outcome.result.status_code == 404


async def test_unreachable_url_is_recorded_not_raised() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        closed_port = sock.getsockname()[1]
    outcome = await render_page(f"http://127.0.0.1:{closed_port}/", FAST)
    assert outcome.html is None
    assert outcome.result.error is not None
    assert "렌더링 실패" in outcome.result.error


async def test_reuses_a_browser_when_one_is_given(fixture_server: str) -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            base = fixture_server
            first = await render_page(f"{base}/product_static.html", FAST, browser=browser)
            second = await render_page(f"{base}/spa_shell.html", FAST, browser=browser)
        finally:
            await browser.close()
    assert first.result.error is None
    assert second.text is not None and "39,000원" in second.text


async def test_keeps_scrolling_when_the_page_grows_after_reaching_the_bottom(
    fixture_server: str,
) -> None:
    config = replace(FAST, bottom_wait_ms=1000)
    outcome = await render_page(f"{fixture_server}/late_growth.html", config)
    assert outcome.text is not None and "LATE-LOADED-SPEC" in outcome.text
    assert outcome.result.scrolled_to_bottom is True


async def test_records_when_the_scroll_limit_stopped_before_the_bottom(
    fixture_server: str,
) -> None:
    config = replace(FAST, max_scroll_steps=1)
    outcome = await render_page(f"{fixture_server}/lazy_content.html", config)
    assert outcome.result.error is None
    assert outcome.result.scrolled_to_bottom is False


async def test_timeout_bounds_the_whole_render_not_just_navigation(fixture_server: str) -> None:
    config = replace(FAST, timeout_s=3)
    started = time.monotonic()
    outcome = await render_page(f"{fixture_server}/broken_timers.html", config)
    assert time.monotonic() - started < 10
    assert outcome.result.error is not None and "시간 초과" in outcome.result.error


async def test_shared_browser_failures_are_recorded_not_raised(fixture_server: str) -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        await browser.close()  # e.g. the browser crashed in the middle of a batch
        outcome = await render_page(f"{fixture_server}/product_static.html", FAST, browser=browser)
    assert outcome.html is None
    assert outcome.result.error is not None and "렌더링 실패" in outcome.result.error
