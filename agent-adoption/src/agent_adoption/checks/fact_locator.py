"""Cause classification: where along the web fetch pipeline each fact disappears.

no usable page (blocked, error)-> BLOCKED
in the web fetch output        -> DELIVERED
converted, cut by the limit    -> TRUNCATED
in raw HTML text, not converted-> LOST_IN_CONVERSION
only in the rendered text      -> JS_DEPENDENT
in no text, seen in screenshot -> IMAGE_ONLY
in no text at all              -> NOT_FOUND (check how the value was written)
"""

from dataclasses import dataclass, replace

from agent_adoption.checks.page_texts import PageTexts
from agent_adoption.config import WebFetchConfig
from agent_adoption.matching import TextIndex, markdown_to_text
from agent_adoption.models import Fact, FactCause, FactLocation, GroundTruth
from agent_adoption.webfetch import html_to_markdown


def locate_facts(
    texts: PageTexts, truth: GroundTruth, config: WebFetchConfig
) -> tuple[FactLocation, ...]:
    rendered = TextIndex(texts.rendered_text or "")
    if texts.raw_html is None or not texts.agent_got_page:
        return tuple(_blocked(fact, rendered) for fact in truth.facts)
    indexes = _Indexes(
        webfetch=TextIndex(texts.webfetch_text),
        full=TextIndex(full_conversion(texts.raw_html, config)),
        raw_text=TextIndex(texts.raw_text),
        raw_source=TextIndex(texts.raw_source),
        rendered=rendered,
    )
    return tuple(_locate(fact, indexes) for fact in truth.facts)


def full_conversion(raw_html: str, config: WebFetchConfig) -> str:
    """The web fetch conversion with the length limit lifted ("" if conversion fails)."""
    unlimited = replace(config, max_chars=max(len(raw_html), 1))
    try:
        return markdown_to_text(html_to_markdown(raw_html, unlimited).markdown)
    except Exception:  # third-party parsers; the collector already recorded the failure
        return ""


@dataclass(frozen=True, kw_only=True)
class _Indexes:
    webfetch: TextIndex
    full: TextIndex
    raw_text: TextIndex
    raw_source: TextIndex
    rendered: TextIndex


def _locate(fact: Fact, indexes: _Indexes) -> FactLocation:
    found = {
        "in_webfetch": indexes.webfetch.contains(fact.value),
        "in_full_conversion": indexes.full.contains(fact.value),
        "in_raw_text": indexes.raw_text.contains(fact.value),
        "in_raw_source": indexes.raw_source.contains(fact.value),
        "in_rendered_text": indexes.rendered.contains(fact.value),
    }
    return FactLocation(fact_key=fact.key, cause=_cause(fact, **found), **found)


def _cause(
    fact: Fact,
    *,
    in_webfetch: bool,
    in_full_conversion: bool,
    in_raw_text: bool,
    in_raw_source: bool,
    in_rendered_text: bool,
) -> FactCause:
    if in_webfetch:
        return FactCause.DELIVERED
    if in_full_conversion:
        return FactCause.TRUNCATED
    if in_raw_text:
        return FactCause.LOST_IN_CONVERSION
    if in_rendered_text or in_raw_source:
        return FactCause.JS_DEPENDENT
    return FactCause.IMAGE_ONLY if fact.from_image else FactCause.NOT_FOUND


def _blocked(fact: Fact, rendered: TextIndex) -> FactLocation:
    return FactLocation(
        fact_key=fact.key,
        in_webfetch=False,
        in_full_conversion=False,
        in_raw_text=False,
        in_raw_source=False,
        in_rendered_text=rendered.contains(fact.value),
        cause=FactCause.BLOCKED,
    )
