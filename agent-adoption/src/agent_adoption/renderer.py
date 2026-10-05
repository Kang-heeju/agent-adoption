"""Render a page in a real browser: what a human sees, after JavaScript runs.

Used only for diagnosis (raw vs rendered) and ground-truth extraction, never as
the measurement input. Failures are recorded in `RenderResult.error`.
"""

from contextlib import suppress
from dataclasses import dataclass

from playwright.async_api import Browser, FloatRect, Page, async_playwright
from playwright.async_api import Error as PlaywrightError

from agent_adoption.config import RenderConfig
from agent_adoption.models import RenderResult

_NETWORK_IDLE_TIMEOUT_MS = 5_000
_ERROR_DETAIL_CHARS = 300

# Scrolls down in steps, waiting for lazy content; stops when the bottom stays put.
_AUTO_SCROLL_JS = """
async ({step, maxSteps, pauseMs}) => {
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const atBottom = () =>
    window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
  let steps = 0;
  while (steps < maxSteps) {
    window.scrollBy(0, step);
    await sleep(pauseMs);
    steps += 1;
    if (atBottom()) {
      await sleep(pauseMs);
      if (atBottom()) break;
    }
  }
  window.scrollTo(0, 0);
  return steps;
}
"""


@dataclass(frozen=True)
class RenderOutcome:
    result: RenderResult
    html: str | None
    text: str | None
    screenshot: bytes | None


async def render_page(
    url: str, config: RenderConfig, *, browser: Browser | None = None
) -> RenderOutcome:
    """Render `url`. Pass `browser` to reuse one browser across many pages."""
    if browser is not None:
        return await _render(browser, url, config)
    try:
        async with async_playwright() as playwright:
            owned_browser = await playwright.chromium.launch()
            try:
                return await _render(owned_browser, url, config)
            finally:
                await owned_browser.close()
    except PlaywrightError as exc:
        return _failure(f"브라우저 실행 실패: {_describe(exc)}")


async def _render(browser: Browser, url: str, config: RenderConfig) -> RenderOutcome:
    context = await browser.new_context(
        user_agent=config.user_agent,
        viewport={"width": config.viewport_width, "height": config.viewport_height},
        locale="ko-KR",
    )
    try:
        page = await context.new_page()
        response = await page.goto(
            url, wait_until="domcontentloaded", timeout=config.timeout_s * 1000
        )
        await _let_page_settle(page, config)
        html = await page.content()
        text = await page.inner_text("body")
        screenshot, screenshot_error = await _screenshot(page, config)
        result = RenderResult(
            final_url=page.url,
            title=await page.title(),
            status_code=response.status if response is not None else None,
            text_chars=len(text),
            error=screenshot_error,
        )
        return RenderOutcome(result=result, html=html, text=text, screenshot=screenshot)
    except PlaywrightError as exc:
        return _failure(f"렌더링 실패: {_describe(exc)}")
    finally:
        await context.close()


async def _let_page_settle(page: Page, config: RenderConfig) -> None:
    # Pages with long-polling never go idle; the scrolling below still loads content.
    with suppress(PlaywrightError):
        await page.wait_for_load_state("networkidle", timeout=_NETWORK_IDLE_TIMEOUT_MS)
    await page.evaluate(
        _AUTO_SCROLL_JS,
        {
            "step": config.scroll_step_px,
            "maxSteps": config.max_scroll_steps,
            "pauseMs": config.scroll_pause_ms,
        },
    )
    await page.wait_for_timeout(config.settle_ms)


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
