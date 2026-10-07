from typing import Any

import pytest

from agent_adoption.config import MeasureConfig
from agent_adoption.measure.accuracy import measure_accuracy
from agent_adoption.measure.llm import LlmRequest, TextPart
from agent_adoption.models import FactCategory, FactCause, GroundTruth

from ..pages import PageBuilder, fact, truth
from .fakes import FakeLlm

RAW = "<html><body><h1>매일두유</h1><p>판매가 16,990원</p><p>용량 190mL</p></body></html>"
RENDERED = "매일두유 판매가 16,990원 용량 190mL 블루투스 5.3"
FACTS = truth(
    fact("sale_price", "16,990원"),
    fact("volume", "190mL"),
    fact("bluetooth", "블루투스 5.3"),
)


def answers(facts: GroundTruth = FACTS, **by_key: str | None) -> dict[str, Any]:
    """A reply as the model gives it: questions are numbered q1, q2... in truth order."""
    ids = {fact.key: f"q{number}" for number, fact in enumerate(facts.facts, start=1)}
    return {"answers": [{"key": ids[key], "answer": answer} for key, answer in by_key.items()]}


async def measure(  # type: ignore[no-untyped-def]
    pages: PageBuilder, llm: FakeLlm, facts: GroundTruth = FACTS, *, trials: int = 1, **build: Any
):
    directory, snapshot = pages.build(RAW, RENDERED, **build)
    return await measure_accuracy(directory, snapshot, facts, llm, MeasureConfig(trials=trials))


async def test_asks_from_the_web_fetch_output_only_and_grades(pages: PageBuilder) -> None:
    llm = FakeLlm(lambda request: answers(sale_price="16990원", volume="190 ml", bluetooth=None))
    report = await measure(pages, llm)

    request: LlmRequest = llm.requests[0]
    assert request.model == MeasureConfig().answer_model
    prompt = "".join(part.text for part in request.parts if isinstance(part, TextPart))
    assert "판매가 16,990원" in prompt  # from webfetch.md
    assert "블루투스" not in prompt.split("질문")[0]  # rendered-only text is not shown
    assert "bluetooth?" in prompt  # but it is asked

    by_key = {item.fact_key: item for item in report.items}
    assert by_key["sale_price"].correct and by_key["volume"].correct
    assert not by_key["bluetooth"].correct and by_key["bluetooth"].answered is None
    assert by_key["bluetooth"].cause is FactCause.JS_DEPENDENT
    assert report.accuracy == pytest.approx(2 / 3)
    assert report.trials == 1
    assert report.usage is not None and report.usage.calls == 1


async def test_missing_keys_in_the_reply_count_as_unanswered(pages: PageBuilder) -> None:
    report = await measure(pages, FakeLlm(lambda request: answers(sale_price="16,990원")))
    assert [item.answered for item in report.items] == ["16,990원", None, None]


async def test_options_are_graded_as_sets(pages: PageBuilder) -> None:
    option = fact("color", "화이트, 블랙").model_copy(update={"category": FactCategory.OPTION})
    facts = GroundTruth(url=FACTS.url, facts=(option,))
    report = await measure(
        pages, FakeLlm(lambda request: answers(facts, color="블랙, 화이트")), facts
    )
    assert report.accuracy == 1.0


async def test_several_trials_are_pooled_and_failures_recorded(pages: PageBuilder) -> None:
    llm = FakeLlm(
        lambda request: answers(sale_price="16,990원", volume="190mL", bluetooth="5.3"),
        fail_with=[None, "모델 호출 실패 (HTTP 529)", None],
    )
    report = await measure(pages, llm, trials=3)
    assert report.trials == 2
    assert len(report.items) == 6
    assert {item.trial for item in report.items} == {0, 2}
    assert report.errors == ("시행 2: 모델 호출 실패 (HTTP 529)",)
    assert report.usage is not None and report.usage.calls == 3  # the failed call was billed


async def test_every_trial_failing_leaves_accuracy_unknown(pages: PageBuilder) -> None:
    llm = FakeLlm(dict, fail_with=["실패"])
    report = await measure(pages, llm)
    assert report.accuracy is None
    assert report.items == ()


async def test_blocked_page_is_not_asked_and_scores_zero(pages: PageBuilder) -> None:
    llm = FakeLlm(dict)
    report = await measure(pages, llm, blocked=True, status_code=403)
    assert llm.requests == []
    assert report.accuracy == 0.0
    assert {item.cause for item in report.items} == {FactCause.BLOCKED}
    assert report.errors and "받지 못해" in report.errors[0]


async def test_no_facts_means_nothing_to_grade(pages: PageBuilder) -> None:
    llm = FakeLlm(dict)
    report = await measure(pages, llm, GroundTruth(url=FACTS.url))
    assert report.accuracy is None
    assert llm.requests == []


async def test_ground_truth_for_another_page_is_rejected(pages: PageBuilder) -> None:
    other = FACTS.model_copy(update={"url": "https://other.example.com/"})
    with pytest.raises(ValueError, match="URL"):
        await measure(pages, FakeLlm(dict), other)


async def test_the_page_url_is_not_shown_to_the_answering_model(pages: PageBuilder) -> None:
    """The URL slug can name the product; only webfetch.md is measurement input."""
    llm = FakeLlm(lambda request: answers(sale_price="16,990원"))
    await measure(pages, llm)
    prompt = "".join(part.text for part in llm.requests[0].parts if isinstance(part, TextPart))
    assert FACTS.url not in prompt


@pytest.mark.parametrize("reply", [{"answers": "invalid"}, {"answers": 123}, {}])
async def test_malformed_replies_are_recorded_as_failed_trials(
    pages: PageBuilder, reply: dict[str, Any]
) -> None:
    report = await measure(pages, FakeLlm(lambda request: reply))
    assert report.accuracy is None
    assert report.errors and "answers" in report.errors[0]
    assert report.usage is not None  # the call was billed


async def test_entries_with_unknown_or_odd_ids_are_ignored(pages: PageBuilder) -> None:
    reply = {
        "answers": [
            {"key": ["q1"], "answer": "16,990원"},
            {"key": "q99", "answer": "16,990원"},
            {"key": "q2", "answer": "190mL"},
        ]
    }
    report = await measure(pages, FakeLlm(lambda request: reply))
    assert [item.answered for item in report.items] == [None, "190mL", None]


async def test_fact_keys_are_not_shown_to_the_answering_model(pages: PageBuilder) -> None:
    """An extracted key can spell the answer ("capacity_256gb"); questions get opaque ids."""
    leaky = GroundTruth(url=FACTS.url, facts=(fact("capacity_256gb", "256GB"),))
    leaky = leaky.model_copy(
        update={"facts": (leaky.facts[0].model_copy(update={"question": "저장 용량은?"}),)}
    )
    llm = FakeLlm(lambda request: answers(leaky, capacity_256gb="256GB"))
    report = await measure(pages, llm, leaky)
    request = llm.requests[0]
    prompt = "".join(part.text for part in request.parts if isinstance(part, TextPart))
    assert "256" not in prompt.split("</page>")[1]
    assert "256" not in str(request.schema)
    assert report.items[0].fact_key == "capacity_256gb"
    assert report.items[0].correct
