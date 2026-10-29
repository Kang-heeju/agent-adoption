"""Render a page in a real browser: what a human sees, after JavaScript runs.

Used only for diagnosis (raw vs rendered) and ground-truth extraction, never as
the measurement input. Failures, including a browser that died and a page that
never finishes within `timeout_s`, are recorded in `RenderResult.error`.

With a `guard` (URLs from the web, week 5) every request the page makes, scripts
and images included, is checked first: a host that resolves to an internal
address is aborted, so a hostile page cannot make the browser probe our network.
"""

import asyncio
from contextlib import suppress
from dataclasses import dataclass
from urllib.parse import urlsplit

from playwright.async_api import Browser, BrowserContext, FloatRect, Page, Route, async_playwright
from playwright.async_api import Error as PlaywrightError

from agent_adoption.config import RenderConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.models import RenderResult
from agent_adoption.net_guard import Resolver, ensure_public_url

_NETWORK_IDLE_TIMEOUT_MS = 5_000
_ERROR_DETAIL_CHARS = 300

# Scrolls down in steps, waiting for lazy content. At the bottom it waits up to
# bottomWaitMs for the page to grow (a slow "load more"), and keeps going if it does.
_AUTO_SCROLL_JS = """
async ({step, maxSteps, pauseMs, bottomWaitMs}) => {
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const height = () => document.documentElement.scrollHeight;
  const atBottom = () => window.innerHeight + window.scrollY >= height() - 2;
  const tick = Math.max(pauseMs, 50);
  const growsWithin = async (ms) => {
    const before = height();
    for (let waited = 0; waited < ms; waited += tick) {
      await sleep(tick);
      if (height() > before) return true;
    }
    return false;
  };
  let steps = 0;
  let reachedBottom = false;
  while (steps < maxSteps) {
    window.scrollBy(0, step);
    await sleep(pauseMs);
    steps += 1;
    if (atBottom() && !(await growsWithin(bottomWaitMs))) {
      reachedBottom = true;
      break;
    }
  }
  window.scrollTo(0, 0);
  return reachedBottom;
}
"""


@dataclass(frozen=True)
class RenderOutcome:
    result: RenderResult
    html: str | None
    text: str | None
    screenshot: bytes | None


async def render_page(
    url: str,
    config: RenderConfig,
    *,
    browser: Browser | None = None,
    guard: Resolver | None = None,
) -> RenderOutcome:
    """Render `url`. Pass `browser` to reuse one browser across many pages."""
    if browser is not None:
        return await _render_within_deadline(browser, url, config, guard)
    try:
        async with async_playwright() as playwright:
            owned_browser = await playwright.chromium.launch()
            try:
                return await _render_within_deadline(owned_browser, url, config, guard)
            finally:
                await owned_browser.close()
    except PlaywrightError as exc:
        return _failure(f"브라우저 실행 실패: {_describe(exc)}")


async def _render_within_deadline(
    browser: Browser, url: str, config: RenderConfig, guard: Resolver | None
) -> RenderOutcome:
    try:
        async with asyncio.timeout(config.timeout_s):
            return await _render(browser, url, config, guard)
    except TimeoutError:
        return _failure(f"시간 초과 ({config.timeout_s}초 안에 렌더링을 마치지 못함)")
    except PlaywrightError as exc:  # includes a shared browser that has died
        return _failure(f"렌더링 실패: {_describe(exc)}")


async def _render(
    browser: Browser, url: str, config: RenderConfig, guard: Resolver | None
) -> RenderOutcome:
    context = await browser.new_context(
        user_agent=config.user_agent,
        viewport={"width": config.viewport_width, "height": config.viewport_height},
        locale="ko-KR",
    )
    try:
        if guard is not None:
            await _guard_requests(context, guard)
        page = await context.new_page()
        response = await page.goto(
            url, wait_until="domcontentloaded", timeout=config.timeout_s * 1000
        )
        scrolled_to_bottom = await _let_page_settle(page, config)
        html = await page.content()
        text = await page.inner_text("body")
        screenshot, screenshot_error = await _screenshot(page, config)
        result = RenderResult(
            final_url=page.url,
            title=await page.title(),
            status_code=response.status if response is not None else None,
            text_chars=len(text),
            scrolled_to_bottom=scrolled_to_bottom,
            error=screenshot_error,
        )
        return RenderOutcome(result=result, html=html, text=text, screenshot=screenshot)
    finally:
        # A crashed browser cannot close the context; the outcome above already stands.
        with suppress(PlaywrightError):
            await context.close()


async def _guard_requests(context: BrowserContext, guard: Resolver) -> None:
    verdicts: dict[str, bool] = {}  # host -> allowed, so each host resolves once

    async def check(route: Route) -> None:
        if await allowed_request(route.request.url, guard, verdicts):
            await route.continue_()
        else:
            await route.abort("blockedbyclient")

    await context.route("**/*", check)


async def allowed_request(url: str, guard: Resolver, verdicts: dict[str, bool]) -> bool:
    """Whether the browser may make this request (data: and blob: never leave it)."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        return parts.scheme in ("data", "blob")
    host = parts.hostname or ""
    if host not in verdicts:
        try:
            await ensure_public_url(url, guard)
        except InvalidUrlError:
            verdicts[host] = False
        else:
            verdicts[host] = True
    return verdicts[host]


async def _let_page_settle(page: Page, config: RenderConfig) -> bool:
    """Scroll through the page so lazy sections load. Returns whether it hit the bottom."""
    # Pages with long-polling never go idle; the scrolling below still loads content.
    with suppress(PlaywrightError):
        await page.wait_for_load_state("networkidle", timeout=_NETWORK_IDLE_TIMEOUT_MS)
    reached_bottom = await page.evaluate(
        _AUTO_SCROLL_JS,
        {
            "step": config.scroll_step_px,
            "maxSteps": config.max_scroll_steps,
            "pauseMs": config.scroll_pause_ms,
            "bottomWaitMs": config.bottom_wait_ms,
        },
    )
    await page.wait_for_timeout(config.settle_ms)
    return bool(reached_bottom)


async def _screenshot(page: Page, config: RenderConfig) -> tuple[bytes | None, str | None]:
    """Full-page JPEG, capped in height. A failure here keeps the rest of the render."""
    try:
        height = await page.evaluate("document.documentElement.scrollHeight")
        clip = FloatRect(
            x=0,
            y=0,
            width=config.viewport_width,
            height=min(int(height), config.max_screenshot_height),
        )
        image = await page.screenshot(
            full_page=True, clip=clip, type="jpeg", quality=config.screenshot_quality
        )
        return image, None
    except PlaywrightError as exc:
        return None, f"스크린샷 실패: {_describe(exc)}"


def _failure(message: str) -> RenderOutcome:
    return RenderOutcome(result=RenderResult(error=message), html=None, text=None, screenshot=None)


def _describe(exc: Exception) -> str:
    first_line = str(exc).strip().splitlines()[0] if str(exc).strip() else ""
    return f"{type(exc).__name__}: {first_line[:_ERROR_DETAIL_CHARS]}"
