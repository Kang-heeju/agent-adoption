"""Collect one URL: raw fetch and browser render in parallel, then the web fetch view.

Each stage records its own failure, so a snapshot is saved even when the site
blocks us or the browser fails: "the agent got nothing" is itself a result.
"""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from playwright.async_api import Browser, async_playwright
from playwright.async_api import Error as PlaywrightError

from agent_adoption.config import CollectConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.models import FrozenModel, PageSnapshot, RenderResult, WebFetchView
from agent_adoption.raw_fetch import RawFetchOutcome, fetch_raw
from agent_adoption.renderer import RenderOutcome, render_page
from agent_adoption.store import (
    Artifacts,
    SavedFiles,
    save_artifacts,
    save_snapshot,
    snapshot_dir,
    unique_dir,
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
    url: str, config: CollectConfig, *, browser: Browser | None = None
) -> CollectedPage:
    """Collect one page. Raises `InvalidUrlError` before any request for bad input."""
    normalized = validate_url(url, allow_private=config.allow_private)
    collected_at = datetime.now(UTC)
    raw, rendered = await asyncio.gather(
        fetch_raw(normalized, config.fetch),
        _maybe_render(normalized, config, browser),
    )
    converted = (
        html_to_markdown(raw.html, config.webfetch, url=raw.result.final_url)
        if raw.html is not None
        else None
    )
    directory = unique_dir(snapshot_dir(config.out_dir, normalized, collected_at))
    saved = save_artifacts(directory, _artifacts(raw, rendered, converted))
    snapshot = PageSnapshot(
        snapshot_id=directory.relative_to(config.out_dir).as_posix(),
        url=normalized,
        collected_at=collected_at,
        raw=_with_updates(raw.result, html_file=saved.raw_html),
        rendered=_rendered_model(rendered, saved),
        webfetch=_webfetch_model(converted, config, saved),
    )
    save_snapshot(directory, snapshot)
    return CollectedPage(snapshot=snapshot, directory=directory)


async def collect_many(
    urls: Sequence[str], config: CollectConfig, *, on_result: ProgressCallback | None = None
) -> list[CollectResult]:
    """Collect pages one by one, sharing a single browser across the batch."""
    if config.skip_render:
        return await _collect_sequentially(urls, config, None, on_result)
    async with async_playwright() as playwright:
        try:
            browser = await playwright.chromium.launch()
        except PlaywrightError:
            # Each page then tries its own launch and records the failure in its render
            # result, so the agent-side collection (raw GET + web fetch) still happens.
            return await _collect_sequentially(urls, config, None, on_result)
        try:
            return await _collect_sequentially(urls, config, browser, on_result)
        finally:
            await browser.close()


async def _collect_sequentially(
    urls: Sequence[str],
    config: CollectConfig,
    browser: Browser | None,
    on_result: ProgressCallback | None,
) -> list[CollectResult]:
    results: list[CollectResult] = []
    for index, url in enumerate(urls, start=1):
        result = await _collect_one(url, config, browser)
        results.append(result)
        if on_result is not None:
            on_result(index, len(urls), result)
    return results


async def _collect_one(url: str, config: CollectConfig, browser: Browser | None) -> CollectResult:
    try:
        page = await collect_page(url, config, browser=browser)
    except InvalidUrlError as exc:
        return CollectResult(url=url, error=str(exc))
    except OSError as exc:
        return CollectResult(url=url, error=f"저장 실패: {exc}")
    return CollectResult(url=url, page=page)


async def _maybe_render(
    url: str, config: CollectConfig, browser: Browser | None
) -> RenderOutcome | None:
    if config.skip_render:
        return None
    return await render_page(url, config.render, browser=browser)


def _artifacts(
    raw: RawFetchOutcome, rendered: RenderOutcome | None, converted: ConvertedPage | None
) -> Artifacts:
    return Artifacts(
        raw_html=raw.html,
        rendered_html=rendered.html if rendered else None,
        rendered_text=rendered.text if rendered else None,
        screenshot=rendered.screenshot if rendered else None,
        markdown=converted.markdown if converted else None,
    )


def _rendered_model(rendered: RenderOutcome | None, saved: SavedFiles) -> RenderResult | None:
    if rendered is None:
        return None
    return _with_updates(
        rendered.result,
        html_file=saved.rendered_html,
        text_file=saved.rendered_text,
        screenshot_file=saved.screenshot,
    )


def _webfetch_model(
    converted: ConvertedPage | None, config: CollectConfig, saved: SavedFiles
) -> WebFetchView:
    if converted is None:
        return WebFetchView(
            mode=config.webfetch.mode,
            used_mode=config.webfetch.mode,
            original_chars=0,
            output_chars=0,
            truncated=False,
            max_chars=config.webfetch.max_chars,
            error="원본 HTML을 받지 못해 web fetch 결과가 없습니다.",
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


def _with_updates[M: FrozenModel](model: M, **updates: object) -> M:
    """Validated copy of a frozen model with some fields replaced."""
    return type(model).model_validate({**model.model_dump(), **updates})
