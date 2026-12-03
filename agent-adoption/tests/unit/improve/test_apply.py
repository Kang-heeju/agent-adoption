from typing import Any

import pytest

from agent_adoption.config import WebFetchConfig
from agent_adoption.improve.apply import (
    IMPROVED_DIR,
    improve_snapshot,
    improved_dir,
    load_improvement,
)
from agent_adoption.measure.llm import LlmRequest
from agent_adoption.models import FixType
from agent_adoption.store import find_snapshot_dirs, load_snapshot

from ..measure.fakes import FakeLlm
from ..pages import FULL, PageBuilder
from .test_fixes import RAW, RENDERED, TRUTH

SHORT = WebFetchConfig(mode=FULL.mode, max_chars=250)


def summary(text: str) -> FakeLlm:
    def respond(request: LlmRequest) -> dict[str, Any]:
        return {"summary": text}

    return FakeLlm(respond)


async def test_writes_an_edited_copy_and_leaves_the_original(pages: PageBuilder) -> None:
    directory, snapshot = pages.build(RAW, RENDERED, screenshot=b"jpg", config=SHORT)
    llm = summary("매일두유는 판매가 16,990원인 두유입니다.")
    target, improvement = await improve_snapshot(directory, snapshot, TRUTH, llm=llm)

    assert target == improved_dir(directory) and target.parent.name == IMPROVED_DIR
    assert (directory / "raw.html").read_text(encoding="utf-8") == RAW
    copy = load_snapshot(target)
    assert copy.url == snapshot.url and copy.snapshot_id.endswith("/improved/all")
    assert "상품 핵심 정보" in (target / "webfetch.md").read_text(encoding="utf-8")
    assert "16,990원인 두유" in (target / "raw.html").read_text(encoding="utf-8")
    assert (target / "rendered.txt").is_file() and (target / "screenshot.jpg").is_file()
    assert improvement.invariance.passed and improvement.usage is not None
    assert FixType.LLM_SUMMARY in {fix.fix_type for fix in improvement.fixes}
    assert improvement.webfetch_chars_after == improvement.webfetch_chars_before == 250  # cut
    assert load_improvement(directory) == (target, improvement)
    assert find_snapshot_dirs(directory.parent) == [directory]  # the copy is not "latest"


async def test_a_summary_that_breaks_a_fact_is_dropped(pages: PageBuilder) -> None:
    directory, snapshot = pages.build(RAW, RENDERED, config=SHORT)
    llm = summary("지금 단 9,900원, 역대급 최저가!")
    _, improvement = await improve_snapshot(directory, snapshot, TRUTH, llm=llm)
    assert FixType.LLM_SUMMARY not in {fix.fix_type for fix in improvement.fixes}
    reason = next(s.reason for s in improvement.skipped if s.fix_type is FixType.LLM_SUMMARY)
    assert "사실 불변 검사 실패" in reason and improvement.invariance.passed
    assert "원본에 없는 숫자" in reason and "{" not in reason  # readable in the report


@pytest.mark.parametrize(
    ("llm", "expected"),
    [
        (None, "모델 없이"),
        (FakeLlm(lambda request: {}, fail_with=["HTTP 529"]), "생성 실패"),
        (FakeLlm(lambda request: {"summary": "  "}), "빈 요약"),
    ],
)
async def test_summary_failures_are_recorded(
    pages: PageBuilder, llm: FakeLlm | None, expected: str
) -> None:
    directory, snapshot = pages.build(RAW, RENDERED, config=SHORT)
    _, improvement = await improve_snapshot(directory, snapshot, TRUTH, llm=llm)
    reasons = [s.reason for s in improvement.skipped if s.fix_type is FixType.LLM_SUMMARY]
    assert expected in reasons[0]


async def test_no_summary_is_asked_for_when_no_fact_is_backed_by_the_page(
    pages: PageBuilder,
) -> None:
    """Values a model read off an image, nobody reviewed, in no text of the page."""
    directory, snapshot = pages.build(RAW, RENDERED, config=SHORT)
    unbacked = tuple(
        fact.updated(value=f"확인 안 된 값 {number}", from_image=True, reviewed=False)
        for number, fact in enumerate(TRUTH.facts)
    )
    llm = summary("두유입니다.")
    _, improvement = await improve_snapshot(
        directory, snapshot, TRUTH.updated(facts=unbacked), llm=llm
    )
    reasons = [s.reason for s in improvement.skipped if s.fix_type is FixType.LLM_SUMMARY]
    assert "검수" in reasons[0] and llm.requests == []


async def test_variants_and_rebuilding_a_copy(pages: PageBuilder) -> None:
    directory, snapshot = pages.build(RAW, RENDERED, config=SHORT)
    only = (FixType.FRONT_LOAD,)
    target, improvement = await improve_snapshot(
        directory, snapshot, TRUTH, wanted=only, variant="front_load"
    )
    assert target.name == "front_load" and [f.fix_type for f in improvement.fixes] == list(only)
    (target / "stale.txt").write_text("old", encoding="utf-8")
    await improve_snapshot(directory, snapshot, TRUTH, wanted=only, variant="front_load")
    assert not (target / "stale.txt").exists()


async def test_needs_raw_html(pages: PageBuilder) -> None:
    directory, snapshot = pages.build(None, RENDERED, raw_error="시간 초과")
    with pytest.raises(ValueError, match="원본 HTML"):
        await improve_snapshot(directory, snapshot, TRUTH)
