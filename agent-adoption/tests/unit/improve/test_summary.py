from typing import Any

from agent_adoption.config import ImproveConfig
from agent_adoption.improve.summary import partially_quoted, write_summary
from agent_adoption.measure.llm import LlmRequest
from agent_adoption.models import Fact, FactCategory, GroundTruth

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
