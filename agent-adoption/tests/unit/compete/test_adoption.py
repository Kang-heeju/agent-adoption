from typing import Any

import pytest

from agent_adoption.compete.adoption import arrange, measure_adoption, step_schema
from agent_adoption.compete.listings import Listing, fetch_failure, target_listing
from agent_adoption.config import CompeteConfig
from agent_adoption.measure.llm import LlmRequest, TextPart

from ..measure.fakes import FakeLlm
from ..pages import URL, PageBuilder

COMPETITORS = [
    Listing(url=f"https://c{n}.example.com/", title=f"경쟁 {n}", snippet="s", content=f"본문 {n}")
    for n in (1, 2)
]
TARGET = Listing(
    url=URL, title="우리 두유", snippet="두유 24개", content="판매가 16,990원", is_target=True
)


def prompt(request: LlmRequest) -> str:
    return "".join(part.text for part in request.parts if isinstance(part, TextPart))


def target_id(request: LlmRequest) -> str:
    """The result id our page has in this request's list."""
    for line in prompt(request).splitlines():
        if line.endswith("우리 두유"):
            return line.split("]")[0].lstrip("[")
    raise AssertionError("target not listed")


def step(
    action: str, fetch: list[str] | None = None, recommend: str | None = None
) -> dict[str, Any]:
    return {"action": action, "fetch": fetch or [], "recommend": recommend, "reason": "가격이 맞음"}


def test_arrange_rotates_our_position_with_the_trial() -> None:
    positions = [arrange(COMPETITORS, TARGET, trial)[1] for trial in range(4)]
    assert positions == [1, 2, 3, 1]
    results, _ = arrange(COMPETITORS, TARGET, 1)
    assert [item.title for item in results] == ["경쟁 1", "우리 두유", "경쟁 2"]


async def test_agent_opens_pages_then_recommends_ours() -> None:
    def respond(request: LlmRequest) -> dict[str, Any]:
        if "열어 본 페이지" not in prompt(request):
            return step("fetch", fetch=["r1", target_id(request), "r1"])
        return step("recommend", recommend=target_id(request))

    llm = FakeLlm(respond)
    report = await measure_adoption("두유 추천", COMPETITORS, TARGET, llm, CompeteConfig(trials=3))

    assert report.trials == 3 and report.selected == 3 and report.visited == 3
    assert report.adoption_rate == 1.0 and report.ci_high == 1.0 and report.ci_low is not None
    assert [run.target_position for run in report.runs] == [1, 2, 3]
    first = report.runs[0]
    assert first.opened == (URL,) and first.calls == 2  # r1 is ours in trial 0; deduplicated
    assert first.recommended_url == URL and first.reason == "가격이 맞음"
    second_call = prompt(llm.requests[1])
    assert '<page id="r1"' in second_call and "판매가 16,990원" in second_call
    assert "남은 fetch 횟수: 2" in second_call
    assert report.usage is not None and report.usage.calls == 6


async def test_fetch_budget_is_enforced_and_then_only_recommend_is_allowed() -> None:
    def respond(request: LlmRequest) -> dict[str, Any]:
        actions = request.schema["properties"]["action"]["enum"]  # type: ignore[index]
        if "fetch" in actions:
            return step("fetch", fetch=["r1", "r2", "r3"])
        return step("recommend", recommend="r3")

    llm = FakeLlm(respond)
    report = await measure_adoption(
        "q", COMPETITORS, TARGET, llm, CompeteConfig(trials=1, max_fetches=2)
    )
    run = report.runs[0]
    assert len(run.opened) == 2 and run.calls == 2
    assert run.recommended_url == COMPETITORS[1].url and not run.adopted and run.visited


async def test_fetching_nothing_new_forces_a_recommendation() -> None:
    replies = [step("fetch", fetch=[]), step("recommend", recommend=None)]
    llm = FakeLlm(lambda request: replies.pop(0))
    report = await measure_adoption("q", COMPETITORS, TARGET, llm, CompeteConfig())
    run = report.runs[0]
    assert run.recommended_url is None and not run.adopted and not run.visited
    assert step_schema(["r1"], can_fetch=False)["properties"]["action"] == {  # type: ignore[index]
        "type": "string",
        "enum": ["recommend"],
    }
    assert llm.requests[1].schema == step_schema(["r1", "r2", "r3"], can_fetch=False)


async def test_failed_runs_are_recorded_and_bad_actions_fail_the_run() -> None:
    llm = FakeLlm(
        lambda request: (
            step("recommend", recommend="r9") if len(llm.requests) > 2 else {"action": "dance"}
        ),
        fail_with=["모델 호출 실패 (HTTP 529)"],
    )
    report = await measure_adoption("q", COMPETITORS, TARGET, llm, CompeteConfig(trials=3))
    assert report.trials == 1 and report.runs[0].trial == 2
    assert report.runs[0].recommended_url is None  # r9 is not in the list
    assert report.errors[0].startswith("시행 1: 모델 호출 실패")
    assert "알 수 없는 action" in report.errors[1]
    assert report.usage is not None and report.usage.calls == 3


async def test_no_finished_run_has_no_rate() -> None:
    llm = FakeLlm(lambda request: {}, fail_with=["x"])
    report = await measure_adoption("q", COMPETITORS, TARGET, llm, CompeteConfig())
    assert report.adoption_rate is None and report.ci_low is None and report.trials == 0


def test_target_listing_uses_title_and_meta_description(pages: PageBuilder) -> None:
    html = (
        '<html><head><title>매일두유 24팩</title><meta name="description" content="두유 최저가">'
        "</head><body><p>판매가 16,990원</p></body></html>"
    )
    directory, snapshot = pages.build(html, "판매가 16,990원")
    listing = target_listing(directory, snapshot, snippet_chars=160)
    assert (listing.title, listing.snippet) == ("매일두유 24팩", "두유 최저가")
    assert "16,990원" in listing.content and listing.is_target


def test_target_listing_falls_back_to_page_text_and_reports_blocks(pages: PageBuilder) -> None:
    directory, snapshot = pages.build("<html><body><p>" + "가" * 300 + "</p></body></html>", None)
    listing = target_listing(directory, snapshot, snippet_chars=10)
    assert listing.title == URL and listing.snippet == "가" * 10

    directory, snapshot = pages.build("<html><body>captcha</body></html>", None, blocked=True)
    listing = target_listing(directory, snapshot, snippet_chars=10)
    assert listing.content == fetch_failure(snapshot)
    assert "차단 페이지" in listing.content


@pytest.mark.parametrize("trials", [0])
def test_config_rejects_bad_values(trials: int) -> None:
    with pytest.raises(ValueError):
        CompeteConfig(trials=trials)
    with pytest.raises(ValueError):
        CompeteConfig(max_fetches=-1)


def test_target_listing_never_shows_the_rendered_title(pages: PageBuilder) -> None:
    directory, snapshot = pages.build("<html><body><p>본문</p></body></html>", "본문")
    assert snapshot.rendered is not None
    rendered = snapshot.updated(rendered=snapshot.rendered.updated(title="JS가 넣은 상품명"))
    assert target_listing(directory, rendered, snippet_chars=10).title == URL
