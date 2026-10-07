"""The texts of one collected page, as each party along the pipeline sees them."""

import re
from dataclasses import dataclass
from pathlib import Path

from bs4 import BeautifulSoup

from agent_adoption.config import WebFetchConfig
from agent_adoption.matching import markdown_to_text
from agent_adoption.models import PageSnapshot
from agent_adoption.store import artifact_file
from agent_adoption.webfetch import html_to_markdown

# <noscript> stays: without JavaScript its content is what a reader actually sees.
_INVISIBLE_TAGS = ("script", "style", "template", "head")
_UNICODE_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")


@dataclass(frozen=True)
class PageTexts:
    raw_html: str | None
    agent_got_page: bool  # False: blocked, error status, nothing received, or no conversion
    raw_text: str  # visible text of the raw HTML, no JavaScript
    raw_source: str  # the raw HTML with \\uXXXX escapes in script data decoded
    converted_text: str  # the web fetch conversion before the length limit, markup removed
    webfetch_text: str  # web fetch markdown with markup removed: what the agent reads
    rendered_html: str | None
    rendered_text: str | None
    robots_txt: str | None


def load_page_texts(directory: Path, snapshot: PageSnapshot) -> PageTexts:
    raw = snapshot.raw
    raw_html = _read(directory, raw.html_file)
    agent_got_page = raw_html is not None and snapshot.has_agent_view
    rendered = snapshot.rendered
    webfetch = snapshot.webfetch
    robots = snapshot.robots_txt
    return PageTexts(
        raw_html=raw_html,
        agent_got_page=agent_got_page,
        raw_text=visible_text(raw_html) if raw_html else "",
        raw_source=_decode_unicode_escapes(raw_html or ""),
        converted_text=_full_conversion(raw_html, snapshot) if agent_got_page else "",
        webfetch_text=markdown_to_text(
            _read(directory, webfetch.markdown_file if webfetch else None) or ""
        ),
        rendered_html=_read(directory, rendered.html_file if rendered else None),
        rendered_text=_read(directory, rendered.text_file if rendered else None),
        robots_txt=_read(directory, robots.file if robots else None),
    )


def visible_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_INVISIBLE_TAGS):
        tag.decompose()
    return soup.get_text("\n")


def _full_conversion(raw_html: str | None, snapshot: PageSnapshot) -> str:
    """Repeat the snapshot's conversion with the length limit lifted ("" if it fails)."""
    if not raw_html or snapshot.webfetch is None:
        return ""
    # The recorded used_mode, not the requested one: a fallback to FULL already happened.
    unlimited = WebFetchConfig(
        mode=snapshot.webfetch.used_mode, max_chars=max(len(raw_html), 1), min_main_chars=0
    )
    try:
        converted = html_to_markdown(raw_html, unlimited, url=snapshot.raw.final_url)
    except Exception:  # third-party parsers; the collector already recorded the failure
        return ""
    return markdown_to_text(converted.markdown)


def _decode_unicode_escapes(text: str) -> str:
    return _UNICODE_ESCAPE.sub(lambda match: chr(int(match.group(1), 16)), text)


def _read(directory: Path, name: str | None) -> str | None:
    path = artifact_file(directory, name)
    return path.read_text(encoding="utf-8") if path is not None and path.is_file() else None
