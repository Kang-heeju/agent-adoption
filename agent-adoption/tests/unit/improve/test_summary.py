from typing import Any

import pytest

from agent_adoption.config import ImproveConfig
from agent_adoption.improve.summary import partially_quoted, quotable_facts, write_summary
from agent_adoption.measure.llm import LlmRequest, TextPart
from agent_adoption.models import Fact, FactCategory, GroundTruth
from agent_adoption.models.static_check import FactCause, FactLocation

from ..measure.fakes import FakeLlm
from ..pages import URL

NAME = "[매일] 매일두유 99.9% (190mL X 24개)"
TRUTH = GroundTruth(
    url=URL,
    facts=(
        Fact(key="name", label="상품명", value=NAME, category=FactCategory.NAME, question="?"),
        Fact(
            key="unit",
            label="판매단위",
            value="박스(24개)",
            category=FactCategory.SPEC,
            question="?",
        ),
        Fact(
            key="price", label="판매가", value="18,900원", category=FactCategory.PRICE, question="?"
        ),
    ),
)
RAW = f"<html><body><h1>{NAME}</h1><p>박스(24개)</p><p>18,900원</p></body></html>"


def test_values_quoted_only_in_part_are_found() -> None:
    split = "[매일] 매일두유 99.9%는 190mL 24개가 한 박스입니다."
    assert partially_quoted(split, TRUTH) == (NAME, "박스(24개)")
    whole = f"{NAME}는 판매가 18900원입니다."  # separators differ, the value is whole
    assert partially_quoted(whole, TRUTH) == ()
    assert partially_quoted("두유입니다.", TRUTH) == ()


async def test_a_summary_that_splits_a_value_is_rejected() -> None:
    def respond(request: LlmRequest) -> dict[str, Any]:
        assert "나누거나 줄이거나 바꾸지 않고" in request.system
        return {"summary": "[매일] 매일두유 99.9%는 190mL 24개 구성입니다."}

    text, failed, usage = await write_summary(
        TRUTH, FakeLlm(respond), ImproveConfig(), raw_html=RAW, rendered_text=None
    )
    assert text is None and usage.calls == 1
    assert failed is not None and NAME in failed.changed_values and not failed.passed


async def test_a_verbatim_summary_is_kept() -> None:
    llm = FakeLlm(lambda request: {"summary": f"{NAME}는 판매가 18,900원인 박스(24개) 상품입니다."})
    text, failed, _ = await write_summary(
        TRUTH, llm, ImproveConfig(), raw_html=RAW, rendered_text=None
    )
    assert failed is None and text is not None and NAME in text


def _location(key: str, *, in_text: bool) -> FactLocation:
    return FactLocation(
        fact_key=key,
        in_webfetch=in_text,
        in_full_conversion=in_text,
        in_raw_text=in_text,
        in_raw_source=in_text,
        in_rendered_text=in_text,
        cause=FactCause.DELIVERED if in_text else FactCause.NOT_FOUND,
    )


def _with_unbacked_fact(value: str, *, reviewed: bool, from_image: bool = True) -> GroundTruth:
    extra = Fact(
        key="extra",
        label="영양정보",
        value=value,
        category=FactCategory.SPEC,
        question="?",
        from_image=from_image,
        reviewed=reviewed,
    )
    return TRUTH.updated(facts=(*TRUTH.facts, extra))


LOCATIONS = (
    _location("name", in_text=True),
    _location("unit", in_text=True),
    _location("price", in_text=True),
    _location("extra", in_text=False),
)


@pytest.mark.parametrize(
    ("value", "from_image"),
    [
        ("95 kcal", True),  # a number: quoting it failed the whole sentence
        ("네이비", False),  # no number, flag not set: it would slip through and count as a gain
    ],
)
async def test_values_no_text_of_the_page_backs_are_left_out_of_the_summary(
    value: str, from_image: bool
) -> None:
    truth = _with_unbacked_fact(value, reviewed=False, from_image=from_image)
    facts = quotable_facts(truth, LOCATIONS)
    assert [fact.key for fact in facts] == ["name", "unit", "price"]

    def respond(request: LlmRequest) -> dict[str, Any]:
        given = "".join(part.text for part in request.parts if isinstance(part, TextPart))
        assert value not in given and "18,900원" in given
        return {"summary": f"{NAME}는 판매가 18,900원인 박스(24개) 상품입니다."}

    text, failed, _ = await write_summary(
        truth, FakeLlm(respond), ImproveConfig(), raw_html=RAW, rendered_text=None, facts=facts
    )
    assert failed is None and text is not None


async def test_a_reviewed_image_value_may_be_quoted() -> None:
    truth = _with_unbacked_fact("95 kcal", reviewed=True)
    facts = quotable_facts(truth, LOCATIONS)
    assert len(facts) == 4

    def respond(request: LlmRequest) -> dict[str, Any]:
        given = "".join(part.text for part in request.parts if isinstance(part, TextPart))
        assert "95 kcal" in given
        return {"summary": f"{NAME}는 판매가 18,900원이고 영양정보는 95 kcal입니다."}

    text, failed, _ = await write_summary(
        truth, FakeLlm(respond), ImproveConfig(), raw_html=RAW, rendered_text=None, facts=facts
    )
    assert failed is None and text is not None and "95 kcal" in text
