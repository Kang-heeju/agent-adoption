from agent_adoption.checks.fact_locator import locate_facts
from agent_adoption.checks.page_texts import load_page_texts
from agent_adoption.config import WebFetchConfig
from agent_adoption.models import ExtractionMode, FactCategory, FactCause

from ..pages import PageBuilder, fact, truth


def causes(pages: PageBuilder, raw_html: str | None, rendered: str | None, **kwargs: object):
    directory, snapshot = pages.build(raw_html, rendered, **kwargs)  # type: ignore[arg-type]
    texts = load_page_texts(directory, snapshot)
    facts = truth(
        fact("price", "16,990원"),
        fact("bluetooth", "블루투스 5.3"),
        fact("spec_image", "출력 10W", from_image=True),
        fact("typo", "없는 값 123"),
    )
    located = locate_facts(texts, facts)
    return {location.fact_key: location for location in located}


def test_classifies_each_fact_by_where_it_disappears(pages: PageBuilder) -> None:
    script = "<script>var spec='블루투스5.3';</script>"
    raw = f"<html><body><h1>스피커</h1><p>판매가 16,990원</p>{script}</body></html>"
    rendered = "스피커\n판매가 16,990원\n블루투스5.3"
    located = causes(pages, raw, rendered)

    assert located["price"].cause is FactCause.DELIVERED
    assert located["price"].in_webfetch and located["price"].in_raw_text

    # Only in <script> data and the rendered page: JavaScript draws it.
    assert located["bluetooth"].cause is FactCause.JS_DEPENDENT
    assert located["bluetooth"].in_raw_source and not located["bluetooth"].in_raw_text

    assert located["spec_image"].cause is FactCause.IMAGE_ONLY
    assert located["typo"].cause is FactCause.NOT_FOUND


def test_text_dropped_by_main_content_extraction_is_lost_in_conversion(
    pages: PageBuilder,
) -> None:
    article = (
        "<article><h1>매일두유</h1>" + "<p>고소한 두유 설명 문장입니다.</p>" * 30 + "</article>"
    )
    raw = f"<html><body><nav>판매가 16,990원</nav>{article}</body></html>"
    config = WebFetchConfig(mode=ExtractionMode.MAIN_CONTENT, min_main_chars=50)
    located = causes(pages, raw, "판매가 16,990원", config=config)
    assert located["price"].in_raw_text and not located["price"].in_webfetch
    assert located["price"].cause is FactCause.LOST_IN_CONVERSION


def test_text_after_the_length_limit_is_truncated(pages: PageBuilder) -> None:
    raw = "<html><body><p>" + "설명 " * 400 + "</p><p>판매가 16,990원</p></body></html>"
    config = WebFetchConfig(mode=ExtractionMode.FULL, max_chars=200)
    located = causes(pages, raw, "판매가 16,990원", config=config)
    assert located["price"].in_full_conversion and not located["price"].in_webfetch
    assert located["price"].cause is FactCause.TRUNCATED


def test_blocked_page_delivers_nothing(pages: PageBuilder) -> None:
    raw = "<html><title>Access Denied</title><body>판매가 16,990원?</body></html>"
    located = causes(pages, raw, "판매가 16,990원", blocked=True, status_code=403)
    assert {location.cause for location in located.values()} == {FactCause.BLOCKED}


def test_missing_raw_page_delivers_nothing(pages: PageBuilder) -> None:
    located = causes(pages, None, "판매가 16,990원")
    assert located["price"].cause is FactCause.BLOCKED
    assert located["price"].in_rendered_text


def test_unicode_escaped_script_data_counts_as_raw_source(pages: PageBuilder) -> None:
    raw = '<html><body><script>{"spec":"\\ube14\\ub8e8\\ud22c\\uc2a4 5.3"}</script></body></html>'
    located = causes(pages, raw, "블루투스 5.3")
    assert located["bluetooth"].in_raw_source
    assert located["bluetooth"].cause is FactCause.JS_DEPENDENT


def test_noscript_text_counts_as_visible_without_javascript(pages: PageBuilder) -> None:
    raw = "<html><body><noscript>판매가 16,990원</noscript></body></html>"
    located = causes(pages, raw, "판매가 16,990원")
    assert located["price"].in_raw_text


def test_option_choices_are_located_one_by_one(pages: PageBuilder) -> None:
    raw = "<html><body><p>색상 선택</p><ul><li>화이트</li><li>블랙</li></ul></body></html>"
    directory, snapshot = pages.build(raw, "색상 선택 화이트 블랙")
    option = fact("color", "화이트, 블랙").updated(category=FactCategory.OPTION)
    [location] = locate_facts(load_page_texts(directory, snapshot), truth(option))
    assert location.cause is FactCause.DELIVERED


def test_values_only_in_script_data_are_lost_in_conversion_not_javascript(
    pages: PageBuilder,
) -> None:
    """Script data that never shows up as rendered text is no evidence of JavaScript drawing it."""
    jsonld = (
        '<script type="application/ld+json">{"price": "16,990원", "output": "출력 10W"}</script>'
    )
    directory, snapshot = pages.build(f"<html><head>{jsonld}</head><body></body></html>", "두유")
    facts = truth(fact("price", "16,990원"), fact("spec_image", "출력 10W", from_image=True))
    located = {
        loc.fact_key: loc for loc in locate_facts(load_page_texts(directory, snapshot), facts)
    }
    assert located["price"].in_raw_source
    assert located["price"].cause is FactCause.LOST_IN_CONVERSION
    assert located["spec_image"].cause is FactCause.IMAGE_ONLY
