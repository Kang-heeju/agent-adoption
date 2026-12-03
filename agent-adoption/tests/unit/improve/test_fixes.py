from agent_adoption.checks.report import run_static_check
from agent_adoption.improve.fixes import (
    NOT_RECEIVED,
    apply_fixes,
    meta_content,
    product_jsonld_data,
    won_amount,
)
from agent_adoption.models import Fact, FactCategory, FixType, GroundTruth
from agent_adoption.webfetch import html_to_markdown

from ..pages import FULL, URL, PageBuilder

RAW = (
    "<html><head><title>두유</title></head><body><nav>" + "메뉴 " * 50 + "</nav>"
    "<h1>매일두유</h1><p>판매가 16,990원</p><footer>" + "꼬리 " * 40 + "용량 190mL</footer>"
    "</body></html>"
)
RENDERED = "매일두유 판매가 16,990원 블루투스 5.3 용량 190mL"


def fact(key: str, label: str, value: str, category: FactCategory, **extra: bool) -> Fact:
    return Fact(key=key, label=label, value=value, category=category, question="?", **extra)


TRUTH = GroundTruth(
    url=URL,
    facts=(
        fact("name", "상품명", "매일두유", FactCategory.NAME),
        fact("sale_price", "판매가", "16,990원", FactCategory.PRICE),
        fact("bt", "블루투스", "5.3", FactCategory.SPEC),  # rendered only: JS
        fact("volume", "용량", "190mL", FactCategory.SPEC),  # after the limit
        fact("weight", "중량", "710g", FactCategory.SPEC, from_image=True, reviewed=True),
        fact("color", "색상", "화이트 3호", FactCategory.SPEC, from_image=True),  # unreviewed
        fact("old", "옛 가격", "9,900원", FactCategory.PRICE),  # nowhere: not restated
    ),
)


def build(pages: PageBuilder, raw: str = RAW, **extra: object):  # type: ignore[no-untyped-def]
    config = FULL.__class__(mode=FULL.mode, max_chars=250)
    directory, snapshot = pages.build(raw, RENDERED, config=config, **extra)  # type: ignore[arg-type]
    return run_static_check(directory, snapshot, TRUTH), config


def test_hidden_and_truncated_facts_become_a_table_at_the_top(pages: PageBuilder) -> None:
    report, config = build(pages)
    result = apply_fixes(RAW, report, TRUTH)
    applied = {fix.fix_type: fix for fix in result.applied}
    assert applied[FixType.TEXT_FOR_HIDDEN].fact_keys == ("bt", "weight")
    assert applied[FixType.FRONT_LOAD].fact_keys == ("volume",)
    markdown = html_to_markdown(result.html, config).markdown
    assert "블루투스" in markdown and "710g" in markdown and "190mL" in markdown
    assert markdown.index("상품 핵심 정보") < markdown.index("메뉴")
    assert "9,900원" not in result.html  # NOT_FOUND facts are never restated
    assert "화이트 3호" not in result.html  # nor unreviewed readings of the screenshot


def test_unreviewed_values_only_an_alt_or_a_script_carries_stay_out_of_the_table(
    pages: PageBuilder,
) -> None:
    """Such a row has a number no text of the page shows: the whole copy failed the
    fact check, and the fixes that were fine went with it."""
    raw = RAW.replace(
        "</footer>",
        '<img alt="영양정보 95 kcal">'
        '<script>var d = {"origin": "원산지 코드 8801"};</script></footer>',
    )
    extra = (
        fact("kcal", "영양정보", "95 kcal", FactCategory.SPEC, from_image=True),
        fact("origin", "원산지", "원산지 코드 8801", FactCategory.SPEC),
    )
    truth = TRUTH.updated(facts=(*TRUTH.facts, *extra))
    config = FULL.__class__(mode=FULL.mode, max_chars=250)
    directory, snapshot = pages.build(raw, RENDERED, config=config)
    report = run_static_check(directory, snapshot, truth)
    result = apply_fixes(raw, report, truth)
    assert "95 kcal" not in _table(result.html) and "8801" not in _table(result.html)

    reviewed = truth.updated(facts=tuple(f.updated(reviewed=True) for f in truth.facts))
    kept = apply_fixes(raw, run_static_check(directory, snapshot, reviewed), reviewed)
    assert "95 kcal" in _table(kept.html)  # a person's review is the backing


def _table(html: str) -> str:
    """The inserted section: what the copy adds in front of the page's own body."""
    return html[: html.index("<nav>")]


def test_jsonld_and_meta_are_added_only_when_missing(pages: PageBuilder) -> None:
    report, _ = build(pages)
    head_fixes = (FixType.PRODUCT_JSONLD, FixType.META_DESCRIPTION)
    result = apply_fixes(RAW, report, TRUTH, wanted=head_fixes)
    assert '"priceCurrency": "KRW"' in result.html and '"price": "16990"' in result.html
    assert '<meta name="description" content="매일두유 · 판매가 16,990원' in result.html
    head = RAW.replace(
        "<title>두유</title>",
        '<title>두유</title><meta name="description" content="x">'
        '<script type="application/ld+json">'
        '{"@type":"Product","name":"a","offers":{"price":"1"}}</script>',
    )
    report, _ = build(pages, head)
    again = apply_fixes(head, report, TRUTH, wanted=head_fixes)
    assert again.html == head and len(again.skipped) == 2


def test_nothing_to_restate_and_summary_only(pages: PageBuilder) -> None:
    truth = GroundTruth(url=URL, facts=(TRUTH.facts[1],))
    report, _ = build(pages)
    result = apply_fixes(RAW, report, truth, wanted=(FixType.TEXT_FOR_HIDDEN, FixType.LLM_SUMMARY))
    assert result.html == RAW and result.skipped[0].fix_type is FixType.TEXT_FOR_HIDDEN
    with_summary = apply_fixes(
        RAW, report, truth, wanted=(FixType.LLM_SUMMARY,), summary="두유 24개입입니다."
    )
    assert "<p>두유 24개입입니다.</p>" in with_summary.html
    assert with_summary.applied[0].fix_type is FixType.LLM_SUMMARY


def test_unreviewed_image_values_are_named_as_the_reason(pages: PageBuilder) -> None:
    """A web run has no reviewed truth: say why its image-only facts stay untouched."""
    raw = (
        "<html><body><h1>매일두유</h1><p>판매가 16,990원 블루투스 5.3 용량 190mL</p></body></html>"
    )
    directory, snapshot = pages.build(raw, RENDERED, config=FULL)
    report = run_static_check(directory, snapshot, TRUTH)
    result = apply_fixes(raw, report, TRUTH, wanted=(FixType.TEXT_FOR_HIDDEN,))
    assert result.applied[0].fact_keys == ("weight",)  # the reviewed one still moves

    unreviewed = TRUTH.updated(facts=tuple(f for f in TRUTH.facts if f.key != "weight"))
    report = run_static_check(directory, snapshot, unreviewed)
    result = apply_fixes(raw, report, unreviewed, wanted=(FixType.TEXT_FOR_HIDDEN,))
    assert result.applied == ()
    assert result.skipped[0].reason == (
        "이미지에만 있는 정답 1개는 사람이 검수한 뒤에만 텍스트로 옮깁니다 "
        "(자동으로 읽은 값은 옮기지 않음)."
    )


def test_a_blocked_page_cannot_be_fixed_by_editing_it(pages: PageBuilder) -> None:
    report, _ = build(pages, blocked=True)
    result = apply_fixes(RAW, report, TRUTH)
    assert result.html == RAW and result.applied == ()
    assert {skip.reason for skip in result.skipped} == {NOT_RECEIVED}


def test_jsonld_needs_a_name_and_a_won_price() -> None:
    no_name = GroundTruth(url=URL, facts=(TRUTH.facts[1],))
    assert product_jsonld_data(no_name) is None
    dollars = GroundTruth(
        url=URL, facts=(TRUTH.facts[0], fact("p", "가격", "$12", FactCategory.PRICE))
    )
    assert product_jsonld_data(dollars) is None
    assert meta_content(GroundTruth(url=URL)) == ""


def test_a_list_price_or_a_unit_price_is_never_restated_as_the_price() -> None:
    """With the sale price not backed by the page, the next price fact took its place."""
    others = (
        fact("list_price", "정가", "19,900원", FactCategory.PRICE),
        fact("per_100ml", "100mL당 가격", "414원", FactCategory.PRICE),
    )
    truth = GroundTruth(url=URL, facts=(TRUTH.facts[0], *others))
    assert product_jsonld_data(truth) is None
    assert meta_content(truth) == "매일두유"
    plain = GroundTruth(
        url=URL, facts=(TRUTH.facts[0], fact("price", "가격", "19,900원", FactCategory.PRICE))
    )
    assert "가격 19,900원" in meta_content(plain) and product_jsonld_data(plain) is not None


def test_the_meta_description_is_never_cut_inside_a_part() -> None:
    """Cut at 160 characters it ended in "판매가 18,": a number the page does not have."""
    price = fact("sale_price", "판매가", "18,900원", FactCategory.PRICE)
    long_name = fact("name", "상품명", "두유" * 75, FactCategory.NAME)
    assert meta_content(GroundTruth(url=URL, facts=(long_name, price))) == "두유" * 75
    longer = fact("name", "상품명", "매일 두유 1000mL " * 20, FactCategory.NAME)
    content = meta_content(GroundTruth(url=URL, facts=(longer, price)))
    assert len(content) <= 160 and content.endswith(("두유", "1000mL", "매일"))


def test_head_fixes_restate_only_values_this_snapshot_backs(pages: PageBuilder) -> None:
    changed = RAW.replace("16,990원", "18,900원")  # the price changed after the review
    directory, snapshot = pages.build(changed, RENDERED.replace("16,990원", "18,900원"))
    report = run_static_check(directory, snapshot, TRUTH)
    head_fixes = (FixType.PRODUCT_JSONLD, FixType.META_DESCRIPTION)
    result = apply_fixes(changed, report, TRUTH, wanted=head_fixes)
    assert "16,990" not in result.html and "16990" not in result.html
    assert result.skipped[0].fix_type is FixType.PRODUCT_JSONLD  # no backed won price
    assert "9,900" not in result.html and "화이트 3호" not in result.html


def test_won_amount_takes_one_amount_or_none() -> None:
    assert won_amount("16,990원 (10% 할인)") == "16990"
    assert won_amount("₩16,990") == "16990"
    assert won_amount("10,000원-20,000원") is None  # a range
    assert won_amount("100g당 1,000원 / 총 16,990원") is None
    assert won_amount("1만 6,990원") is None and won_amount("16990") is None
