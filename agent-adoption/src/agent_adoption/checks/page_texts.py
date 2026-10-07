"""The texts of one collected page, as each party along the pipeline sees them."""

import re
from dataclasses import dataclass
from pathlib import Path

from bs4 import BeautifulSoup

from agent_adoption.matching import markdown_to_text
from agent_adoption.models import PageSnapshot

# <noscript> stays: without JavaScript its content is what a reader actually sees.
_INVISIBLE_TAGS = ("script", "style", "template", "head")
_UNICODE_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")


@dataclass(frozen=True)
class PageTexts:
    raw_html: str | None
    agent_got_page: bool  # False: blocked, error status, or nothing received
    raw_text: str  # visible text of the raw HTML, no JavaScript
    raw_source: str  # the raw HTML with \\uXXXX escapes in script data decoded
    rendered_text: str | None
    webfetch_text: str  # web fetch markdown with markup removed


def load_page_texts(directory: Path, snapshot: PageSnapshot) -> PageTexts:
    raw_html = _read(directory, snapshot.raw.html_file)
    rendered = snapshot.rendered
    markdown = _read(directory, snapshot.webfetch.markdown_file if snapshot.webfetch else None)
    raw = snapshot.raw
    return PageTexts(
        raw_html=raw_html,
        agent_got_page=raw_html is not None and not raw.blocked and raw.error is None,
        raw_text=visible_text(raw_html) if raw_html else "",
        raw_source=_decode_unicode_escapes(raw_html or ""),
        rendered_text=_read(directory, rendered.text_file if rendered else None),
        webfetch_text=markdown_to_text(markdown or ""),
    )


def visible_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_INVISIBLE_TAGS):
        tag.decompose()
    return soup.get_text("\n")


def _decode_unicode_escapes(text: str) -> str:
    return _UNICODE_ESCAPE.sub(lambda match: chr(int(match.group(1), 16)), text)


def _read(directory: Path, name: str | None) -> str | None:
    if name is None:
        return None
    path = directory / name
    return path.read_text(encoding="utf-8") if path.exists() else None
