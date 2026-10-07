"""Cause classification: where along the web fetch pipeline each fact disappears.

no usable page (blocked, error)  -> BLOCKED
in the web fetch output          -> DELIVERED
converted, cut by the limit      -> TRUNCATED
in raw HTML text, not converted  -> LOST_IN_CONVERSION
in the rendered text only        -> JS_DEPENDENT (JavaScript put it on screen)
in no text, seen in screenshot   -> IMAGE_ONLY
only in raw <script> data        -> LOST_IN_CONVERSION (in the HTML, never as text)
in no text at all                -> NOT_FOUND (check how the value was written)
"""

from dataclasses import dataclass

from agent_adoption.checks.page_texts import PageTexts
from agent_adoption.matching import TextIndex
from agent_adoption.models import Fact, FactCause, FactLocation, GroundTruth


def locate_facts(texts: PageTexts, truth: GroundTruth) -> tuple[FactLocation, ...]:
    rendered = TextIndex(texts.rendered_text or "")
    if not texts.agent_got_page:
        return tuple(_blocked(fact, rendered) for fact in truth.facts)
    indexes = _Indexes(
        webfetch=TextIndex(texts.webfetch_text),
        full=TextIndex(texts.converted_text),
        raw_text=TextIndex(texts.raw_text),
        raw_source=TextIndex(texts.raw_source),
        rendered=rendered,
    )
    return tuple(_locate(fact, indexes) for fact in truth.facts)


@dataclass(frozen=True, kw_only=True)
class _Indexes:
    webfetch: TextIndex
    full: TextIndex
    raw_text: TextIndex
    raw_source: TextIndex
    rendered: TextIndex


def _locate(fact: Fact, indexes: _Indexes) -> FactLocation:
    found = {
        "in_webfetch": _carries(indexes.webfetch, fact),
        "in_full_conversion": _carries(indexes.full, fact),
        "in_raw_text": _carries(indexes.raw_text, fact),
        "in_raw_source": _carries(indexes.raw_source, fact),
        "in_rendered_text": _carries(indexes.rendered, fact),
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
    if in_rendered_text:
        return FactCause.JS_DEPENDENT
    if fact.from_image:
        return FactCause.IMAGE_ONLY
    return FactCause.LOST_IN_CONVERSION if in_raw_source else FactCause.NOT_FOUND


def _carries(index: TextIndex, fact: Fact) -> bool:
    return all(index.contains(value) for value in fact.search_values)


def _blocked(fact: Fact, rendered: TextIndex) -> FactLocation:
    return FactLocation(
        fact_key=fact.key,
        in_webfetch=False,
        in_full_conversion=False,
        in_raw_text=False,
        in_raw_source=False,
        in_rendered_text=_carries(rendered, fact),
        cause=FactCause.BLOCKED,
    )
