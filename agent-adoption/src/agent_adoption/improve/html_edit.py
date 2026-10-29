"""Insert fragments into raw HTML as text, leaving every other byte as it was.

Re-serializing the whole document through a parser would also reformat parts we
never meant to touch, and before/after must differ only by the fix (plan rule 3).
"""

import html
import json
import re
from collections.abc import Sequence

_BODY_OPEN = re.compile(r"<body\b[^>]*>", re.IGNORECASE)
_HEAD_CLOSE = re.compile(r"</head\s*>", re.IGNORECASE)
_HTML_OPEN = re.compile(r"<html\b[^>]*>", re.IGNORECASE)
SUMMARY_ID = "agent-product-summary"


def insert_at_body_start(document: str, fragment: str) -> str:
    match = _BODY_OPEN.search(document)
    if match is None:
        return _after(document, _HTML_OPEN, fragment)
    return document[: match.end()] + "\n" + fragment + "\n" + document[match.end() :]


def insert_in_head(document: str, fragment: str) -> str:
    match = _HEAD_CLOSE.search(document)
    if match is None:
        return _after(document, _HTML_OPEN, fragment)
    return document[: match.start()] + fragment + "\n" + document[match.start() :]


def summary_section(rows: Sequence[tuple[str, str]], paragraph: str | None = None) -> str:
    """A visible "상품 핵심 정보" block: an optional summary sentence and a label/value table."""
    lines = [f'<section id="{SUMMARY_ID}" aria-label="상품 핵심 정보">', "<h2>상품 핵심 정보</h2>"]
    if paragraph:
        lines.append(f"<p>{html.escape(paragraph)}</p>")
    if rows:
        lines.append("<table><tbody>")
        lines.extend(
            f"<tr><th>{html.escape(label)}</th><td>{html.escape(value)}</td></tr>"
            for label, value in rows
        )
        lines.append("</tbody></table>")
    lines.append("</section>")
    return "\n".join(lines)


def meta_description_tag(content: str) -> str:
    return f'<meta name="description" content="{html.escape(content, quote=True)}">'


def jsonld_script(data: dict[str, object]) -> str:
    # "</" cannot end the script early once escaped.
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{payload}</script>'


def _after(document: str, pattern: re.Pattern[str], fragment: str) -> str:
    match = pattern.search(document)
    if match is None:
        return fragment + "\n" + document
    return document[: match.end()] + "\n" + fragment + "\n" + document[match.end() :]
