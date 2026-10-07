"""Simulate what a web-fetch AI agent reads from a page.

Pipeline: original HTML (no JavaScript) -> conversion to markdown (whole page by
default, or main-content extraction) -> length limit. Data that only lives in
<script> (e.g. JSON-LD) or in images (except alt text) is lost along the way, as it
is for any reader without a browser.

This is a fixed, query-independent approximation, not a copy of any one product:
real tools differ in extraction, count their limit in tokens rather than
characters, and some pick query-relevant passages. The settings were fixed in
week 2 on the dev samples (see WebFetchConfig); read results as "what this
simulator sees".
"""

import re
from dataclasses import dataclass

import trafilatura
from bs4 import BeautifulSoup
from markdownify import markdownify

from agent_adoption.config import WebFetchConfig
from agent_adoption.models import ExtractionMode

# <noscript> is kept: without JavaScript its content is exactly what the reader gets.
_NON_CONTENT_TAGS = ("script", "style", "template", "svg", "iframe", "head")
_BLANK_LINE_RUNS = re.compile(r"\n{3,}")
_TRAILING_SPACES = re.compile(r"[ \t]+\n")


@dataclass(frozen=True)
class ConvertedPage:
    markdown: str
    used_mode: ExtractionMode
    original_chars: int
    truncated: bool


def html_to_markdown(html: str, config: WebFetchConfig, *, url: str | None = None) -> ConvertedPage:
    """Convert HTML to the markdown an agent would read, applying the length limit."""
    raw_markdown, used_mode = _extract(html, config, url)
    normalized = _normalize(raw_markdown)
    return ConvertedPage(
        markdown=normalized[: config.max_chars],
        used_mode=used_mode,
        original_chars=len(normalized),
        truncated=len(normalized) > config.max_chars,
    )


def _extract(html: str, config: WebFetchConfig, url: str | None) -> tuple[str, ExtractionMode]:
    if not html.strip():
        return "", config.mode
    if config.mode is ExtractionMode.MAIN_CONTENT:
        main = _main_content_markdown(html, url)
        if main is not None and len(main.strip()) >= config.min_main_chars:
            return main, ExtractionMode.MAIN_CONTENT
    return _full_markdown(html), ExtractionMode.FULL


def _main_content_markdown(html: str, url: str | None) -> str | None:
    result = trafilatura.extract(
        html,
        url=url,
        output_format="markdown",
        include_tables=True,
        include_images=True,
        include_links=False,
        favor_recall=True,
    )
    return result if isinstance(result, str) else None


def _full_markdown(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_NON_CONTENT_TAGS):
        tag.decompose()
    _drop_inline_data(soup)
    root = soup.body or soup
    return str(markdownify(str(root), heading_style="ATX", bullets="-"))


def _drop_inline_data(soup: BeautifulSoup) -> None:
    """Remove data: URIs (inline icons, base64 images): no words, only length.

    Alt text and link text stay. Firecrawl drops base64 images by default for the
    same reason; main-content extraction (trafilatura) already leaves them out.
    """
    for tag in soup.find_all(["img", "source", "a"]):
        for attribute in ("src", "srcset", "href"):
            if str(tag.get(attribute, "")).lstrip().lower().startswith("data:"):
                del tag[attribute]


def _normalize(markdown: str) -> str:
    text = _TRAILING_SPACES.sub("\n", markdown.replace("\r\n", "\n"))
    return _BLANK_LINE_RUNS.sub("\n\n", text).strip()
