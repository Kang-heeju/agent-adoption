"""Collect one URL: raw fetch (then site files) and browser render in parallel, then
the web fetch view.

Site files are fetched from the host the raw fetch ended on: after a redirect to
another host, that host's robots.txt governs the page the agent reads.

Each stage records its own failure, so a snapshot is saved even when the site
blocks us or the browser fails: "the agent got nothing" is itself a result.

`guard` (URLs from the web, week 5) resolves hosts before any request: a URL whose
host resolves to an internal address is refused up front, and every redirect hop,
site file and browser sub-request is checked the same way.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from playwright.async_api import Browser, async_playwright
from playwright.async_api import Error as PlaywrightError

from agent_adoption.browser_launch import launch_browser
from agent_adoption.config import CollectConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.models import PageSnapshot, RenderResult, SiteFile, WebFetchView
from agent_adoption.net_guard import Resolver, ensure_public_url
from agent_adoption.raw_fetch import RawFetchOutcome, fetch_raw
from agent_adoption.renderer import RenderOutcome, render_page
from agent_adoption.site_files import LLMS_TXT, ROBOTS_TXT, SiteFileOutcome, fetch_site_files
from agent_adoption.store import (
    Artifacts,
    SavedFiles,
    claim_dir,
    save_artifacts,
    save_snapshot,
    snapshot_dir,
)
from agent_adoption.urls import validate_url
from agent_adoption.webfetch import ConvertedPage, html_to_markdown


@dataclass(frozen=True)
class CollectedPage:
    snapshot: PageSnapshot
    directory: Path


@dataclass(frozen=True)
class CollectResult:
    """Outcome of one URL in a batch: either a collected page or an input error."""

    url: str
    page: CollectedPage | None = None
    error: str | None = None


ProgressCallback = Callable[[int, int, CollectResult], None]


async def collect_page(
    url: str,
    config: CollectConfig,
    *,
    browser: Browser | None = None,
    guard: Resolver | None = None,
) -> CollectedPage:
    """Collect one page. Raises `InvalidUrlError` before any request for bad input."""
    normalized = validate_url(url, allow_private=config.allow_private)
    if guard is not None:
        await ensure_public_url(normalized, guard)
    collected_at = datetime.now(UTC)
    (raw, site_files), rendered = await asyncio.gather(
        _raw_and_site_files(normalized, config, guard),
        _maybe_render(normalized, config, browser, guard),
    )
    converted, convert_error = _convert(raw, config)
    directory = claim_dir(snapshot_dir(config.out_dir, normalized, collected_at))
    robots, llms = site_files[ROBOTS_TXT], site_files[LLMS_TXT]
    saved = save_artifacts(directory, _artifacts(raw, rendered, converted, robots, llms))
    snapshot = PageSnapshot(
        snapshot_id=directory.relative_to(config.out_dir).as_posix(),
        url=normalized,
        collected_at=collected_at,
        raw=raw.result.updated(html_file=saved.raw_html),
        rendered=_rendered_model(rendered, saved),
        webfetch=_webfetch_model(converted, convert_error, config, saved),
        robots_txt=_site_file_model(robots, saved.robots_txt),
        llms_txt=_site_file_model(llms, saved.llms_txt),
    )
    save_snapshot(directory, snapshot)
    return CollectedPage(snapshot=snapshot, directory=directory)


async def _raw_and_site_files(
    url: str, config: CollectConfig, guard: Resolver | None
) -> tuple[RawFetchOutcome, dict[str, SiteFileOutcome]]:
    raw = await fetch_raw(url, config.fetch, allow_private=config.allow_private, guard=guard)
    site_url = raw.result.final_url or url  # every hop was validated by the raw fetch
    site_files = await fetch_site_files(
        site_url, config.fetch, allow_private=config.allow_private, guard=guard
    )
    return raw, site_files


async def collect_many(
    urls: Sequence[str],
    config: CollectConfig,
    *,
    on_result: ProgressCallback | None = None,
    guard: Resolver | None = None,
) -> list[CollectResult]:
    """Collect pages one by one, sharing a single browser across the batch."""
    if config.skip_render:
        return await _collect_sequentially(urls, config, None, on_result, guard)
    async with _shared_browser() as browser:
        return await _collect_sequentially(urls, config, browser, on_result, guard)


@asynccontextmanager
async def _shared_browser() -> AsyncIterator[Browser | None]:
    """One browser for the whole batch, or None if it cannot start.

    With None, each page tries its own launch and records any failure in its render
    result, so the agent-side collection (raw GET + web fetch) still happens.
    """
    try:
        playwright = await async_playwright().start()
    except PlaywrightError:
        yield None
        return
    try:
        browser = await launch_browser(playwright)
    except (PlaywrightError, ValueError):  # ValueError: bad browser choice
        await playwright.stop()
        yield None
        return
    try:
        yield browser
    finally:
        with suppress(PlaywrightError):  # it may already have crashed
            await browser.close()
        await playwright.stop()


async def _collect_sequentially(
    urls: Sequence[str],
    config: CollectConfig,
    browser: Browser | None,
    on_result: ProgressCallback | None,
    guard: Resolver | None,
) -> list[CollectResult]:
    results: list[CollectResult] = []
    for index, url in enumerate(urls, start=1):
        result = await _collect_one(url, config, browser, guard)
        results.append(result)
        if on_result is not None:
            on_result(index, len(urls), result)
    return results


async def _collect_one(
    url: str, config: CollectConfig, browser: Browser | None, guard: Resolver | None
) -> CollectResult:
    try:
        page = await collect_page(url, config, browser=browser, guard=guard)
    except InvalidUrlError as exc:
        return CollectResult(url=url, error=str(exc))
    except OSError as exc:
        return CollectResult(url=url, error=f"저장 실패: {exc}")
    return CollectResult(url=url, page=page)


async def _maybe_render(
    url: str, config: CollectConfig, browser: Browser | None, guard: Resolver | None
) -> RenderOutcome | None:
    if config.skip_render:
        return None
    return await render_page(url, config.render, browser=browser, guard=guard)


def _artifacts(
    raw: RawFetchOutcome,
    rendered: RenderOutcome | None,
    converted: ConvertedPage | None,
    robots: SiteFileOutcome,
    llms: SiteFileOutcome,
) -> Artifacts:
    return Artifacts(
        raw_html=raw.html,
        rendered_html=rendered.html if rendered else None,
        rendered_text=rendered.text if rendered else None,
        screenshot=rendered.screenshot if rendered else None,
        markdown=converted.markdown if converted else None,
        robots_txt=robots.text,
        llms_txt=llms.text,
    )


def _site_file_model(outcome: SiteFileOutcome, saved_file: str | None) -> SiteFile:
    return outcome.result.updated(file=saved_file)


def _rendered_model(rendered: RenderOutcome | None, saved: SavedFiles) -> RenderResult | None:
    if rendered is None:
        return None
    return rendered.result.updated(
        html_file=saved.rendered_html,
        text_file=saved.rendered_text,
        screenshot_file=saved.screenshot,
    )


def _convert(
    raw: RawFetchOutcome, config: CollectConfig
) -> tuple[ConvertedPage | None, str | None]:
    if raw.html is None:
        return None, "원본 HTML을 받지 못해 web fetch 결과가 없습니다."
    try:
        return html_to_markdown(raw.html, config.webfetch, url=raw.result.final_url), None
    except Exception as exc:  # third-party parsers on arbitrary HTML (e.g. RecursionError)
        return None, f"마크다운 변환 실패: {type(exc).__name__}: {exc}"


def _webfetch_model(
    converted: ConvertedPage | None,
    convert_error: str | None,
    config: CollectConfig,
    saved: SavedFiles,
) -> WebFetchView:
    if converted is None:
        return WebFetchView(
            mode=config.webfetch.mode,
            used_mode=config.webfetch.mode,
            original_chars=0,
            output_chars=0,
            truncated=False,
            max_chars=config.webfetch.max_chars,
            error=convert_error,
        )
    return WebFetchView(
        mode=config.webfetch.mode,
        used_mode=converted.used_mode,
        original_chars=converted.original_chars,
        output_chars=len(converted.markdown),
        truncated=converted.truncated,
        max_chars=config.webfetch.max_chars,
        markdown_file=saved.markdown,
    )
