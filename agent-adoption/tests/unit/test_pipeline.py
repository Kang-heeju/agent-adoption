from pathlib import Path
from typing import Any

import pytest

from agent_adoption import pipeline
from agent_adoption.collector import CollectedPage
from agent_adoption.config import CollectConfig, CompeteConfig, MeasureConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.models import AnalysisResult, QuerySet, SearchQuery, SkippedFix
from agent_adoption.pipeline import STEPS, RunOptions, run_pipeline
from agent_adoption.store import ANALYSIS_FILE, find_queries, save_model, truth_path

from .compete.helpers import FakeCollect, FakeSearch, hit
from .improve.test_apply import SHORT
from .improve.test_compare import reader
from .improve.test_fixes import RAW, RENDERED, TRUTH
from .measure.fakes import FakeLlm
from .pages import URL, PageBuilder


async def public(host: str) -> list[str]:
    return ["93.184.215.14"]


def respond(request: Any) -> dict[str, Any]:
    properties = request.schema["properties"]
    if "queries" in properties:
        return {"queries": [{"text": "두유 추천해줘", "search_terms": "두유", "rationale": "-"}]}
    if "summary" in properties:
        return {"summary": "매일두유입니다."}
    return reader(request)


@pytest.fixture
def collect(pages: PageBuilder, monkeypatch: pytest.MonkeyPatch) -> FakeCollect:
    fake = FakeCollect(pages)
    monkeypatch.setattr(pipeline, "collect_many", fake)
    return fake


@pytest.fixture
def options(
    pages: PageBuilder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, collect: FakeCollect
) -> RunOptions:
    async def fake_collect_page(url: str, config: CollectConfig, **_: object) -> CollectedPage:
        directory, snapshot = pages.build(RAW, RENDERED, config=SHORT, url=url)
        return CollectedPage(snapshot=snapshot, directory=directory)

    monkeypatch.setattr(pipeline, "collect_page", fake_collect_page)
    truth_dir = tmp_path / "truth"
    target = truth_path(truth_dir, URL)
    save_model(target.parent, target.name, TRUTH)
    return RunOptions(
        truth_dir=truth_dir,
        queries_dir=tmp_path / "queries",
        arenas_dir=tmp_path / "arenas",
        measure=MeasureConfig(trials=1),
        compete=CompeteConfig(trials=2, results=1),
    )


async def test_a_search_without_competitors_measures_no_adoption(
    options: RunOptions, collect: FakeCollect
) -> None:
    """Alone in the result list our page is always picked: that is not 100% adoption."""
    outcome = await run_pipeline(URL, options, llm=FakeLlm(respond), search=FakeSearch(()))
    result = outcome.result
    assert result.baseline is not None and result.baseline.adoption == ()
    assert any("경쟁 페이지를 찾지 못해" in error for error in result.errors)
    assert result.baseline.accuracy is not None  # the rest of the analysis goes on


async def test_runs_the_model_failed_are_named_at_the_top(options: RunOptions) -> None:
    """They are left out of the rate; the report said nothing unless a tab was opened."""
    llm = FakeLlm(respond, fail_with=["한도 초과"])  # the first call: the original's one run
    outcome = await run_pipeline(URL, options, llm=llm, search=None)
    assert any(
        "원본 인지 정확도 측정에서 시행 1회가 실패" in error and "한도 초과" in error
        for error in outcome.result.errors
    )


async def test_one_url_end_to_end(options: RunOptions, collect: FakeCollect) -> None:
    steps: list[str] = []
    search = FakeSearch((hit(1, "https://rival.example.com/p"),))
    outcome = await run_pipeline(
        URL,
        options,
        llm=FakeLlm(respond),
        search=search,
        guard=public,
        progress=steps.append,
        run_id="job1",
    )
    result = outcome.result
    assert steps == list(STEPS)
    assert result.run_id == "job1" and result.errors == ()
    assert result.static_check is not None and result.ground_truth == TRUTH
    assert result.baseline is not None and result.baseline.accuracy is not None
    assert result.baseline.adoption[0].query == "두유 추천해줘"
    assert result.comparison is not None
    assert [test.metric for test in result.comparison.tests] == ["accuracy", "adoption"]
    saved = AnalysisResult.model_validate_json((outcome.directory / ANALYSIS_FILE).read_text())
    assert saved == result
    assert find_queries(URL, options.queries_dir) is not None
    assert collect.guards == [public]  # search results are web input too

    again = await run_pipeline(URL, options, llm=FakeLlm(respond), search=search)
    assert len(search.calls) == 1  # frozen search results are reused
    assert again.result.comparison is not None


async def test_without_a_model_or_search_key_the_static_check_still_runs(
    options: RunOptions, tmp_path: Path
) -> None:
    no_truth = RunOptions(truth_dir=tmp_path / "empty", collect=options.collect)
    outcome = await run_pipeline(URL, no_truth, llm=None, search=None)
    assert outcome.result.static_check is not None and outcome.result.baseline is None
    assert "모델이 없어" in outcome.result.errors[0]

    no_search = await run_pipeline(URL, options, llm=FakeLlm(respond), search=None)
    assert any("SERPAPI_API_KEY" in error for error in no_search.result.errors)
    assert no_search.result.baseline is not None and no_search.result.baseline.adoption == ()


async def test_step_failures_are_recorded(
    options: RunOptions, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*args: object, **kwargs: object) -> None:
        raise ValueError("깨진 스냅샷")

    monkeypatch.setattr(pipeline, "improve_snapshot", broken)
    llm = FakeLlm(respond)
    outcome = await run_pipeline(URL, options, llm=llm, search=None)
    assert any("개선 사본 생성 실패: 깨진 스냅샷" in error for error in outcome.result.errors)
    assert outcome.result.comparison is None

    monkeypatch.setattr(pipeline, "measure_set", broken)
    outcome = await run_pipeline(URL, options, llm=llm, search=None)
    assert any("측정 실패" in error for error in outcome.result.errors)


async def test_truth_is_extracted_when_missing_and_failures_recorded(
    options: RunOptions, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def extract(*args: object) -> object:
        return TRUTH

    monkeypatch.setattr(pipeline, "extract_ground_truth", extract)
    fresh = RunOptions(truth_dir=tmp_path / "new", measure=MeasureConfig(trials=1), adoption=False)
    outcome = await run_pipeline(URL, fresh, llm=FakeLlm(respond), search=None)
    assert outcome.result.ground_truth == TRUTH and truth_path(tmp_path / "new", URL).is_file()

    async def fail(*args: object) -> object:
        raise ValueError("렌더링 결과가 없어")

    monkeypatch.setattr(pipeline, "extract_ground_truth", fail)
    other = RunOptions(truth_dir=tmp_path / "other", adoption=False)
    outcome = await run_pipeline(URL, other, llm=FakeLlm(respond), search=None)
    assert outcome.result.ground_truth is None and "정답 추출 실패" in outcome.result.errors[0]


@pytest.mark.parametrize(
    ("cause", "reported"),
    [
        ("렌더링 실패: 시간 초과", "화면 렌더링 실패: 시간 초과"),
        # A managed Chrome kills automated windows: point at the bundled browser.
        ("렌더링 실패: Target page has been closed", "AGENT_ADOPTION_BROWSER=chromium"),
    ],
)
async def test_a_failed_render_is_reported_with_its_cause(
    cause: str, reported: str, pages: PageBuilder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without the cause the report only says the truth is missing."""

    async def collect_unrendered(url: str, config: CollectConfig, **_: object) -> CollectedPage:
        directory, snapshot = pages.build(RAW, RENDERED, config=SHORT, url=url)
        assert snapshot.rendered is not None
        broken = snapshot.rendered.model_copy(update={"error": cause})
        return CollectedPage(
            snapshot=snapshot.model_copy(update={"rendered": broken}), directory=directory
        )

    monkeypatch.setattr(pipeline, "collect_page", collect_unrendered)
    bare = RunOptions(truth_dir=tmp_path / "none", adoption=False)
    outcome = await run_pipeline(URL, bare, llm=None, search=None)
    assert reported in outcome.result.errors[0]


@pytest.mark.parametrize(
    ("status", "reported"),
    [
        (403, "쇼핑몰이 접속을 막았습니다 (HTTP 403)"),
        (404, "페이지가 오류로 응답했습니다 (HTTP 404)"),
    ],
)
async def test_an_error_page_in_the_browser_is_the_cause_and_is_not_read_for_the_truth(
    status: int,
    reported: str,
    pages: PageBuilder,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A shop that refuses the browser too (Coupang): extracting from its error page
    only reported "no usable facts", which hid why."""

    async def collect_refused(url: str, config: CollectConfig, **_: object) -> CollectedPage:
        directory, snapshot = pages.build(RAW, RENDERED, config=SHORT, url=url)
        assert snapshot.rendered is not None
        refused = snapshot.rendered.model_copy(update={"status_code": status})
        return CollectedPage(
            snapshot=snapshot.model_copy(update={"rendered": refused}), directory=directory
        )

    async def extract(*args: object) -> object:
        raise AssertionError("an error page must not be read for the truth")

    monkeypatch.setattr(pipeline, "collect_page", collect_refused)
    monkeypatch.setattr(pipeline, "extract_ground_truth", extract)
    bare = RunOptions(truth_dir=tmp_path / "none", adoption=False)
    outcome = await run_pipeline(URL, bare, llm=FakeLlm(respond), search=None)
    assert outcome.result.ground_truth is None
    (message,) = outcome.result.errors
    assert message.startswith(reported) and "정답을 만들 수 없" in message


async def test_a_reviewed_truth_is_still_used_when_the_browser_gets_an_error_page(
    options: RunOptions, pages: PageBuilder, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def collect_refused(url: str, config: CollectConfig, **_: object) -> CollectedPage:
        directory, snapshot = pages.build(RAW, RENDERED, config=SHORT, url=url)
        assert snapshot.rendered is not None
        refused = snapshot.rendered.model_copy(update={"status_code": 403})
        return CollectedPage(
            snapshot=snapshot.model_copy(update={"rendered": refused}), directory=directory
        )

    monkeypatch.setattr(pipeline, "collect_page", collect_refused)
    outcome = await run_pipeline(URL, options, llm=None, search=None)
    assert outcome.result.ground_truth == TRUTH


BLOCKED = "에이전트가 페이지를 받지 못함"
NO_FACT = "해당하는 정답 항목이 없습니다."


@pytest.mark.parametrize(
    ("skipped", "reported"),
    [
        # every fix skipped for one reason: say it once
        (
            (("front_load", BLOCKED), ("llm_summary", BLOCKED)),
            f"적용할 수 있는 수정이 없어 재측정하지 않았습니다: {BLOCKED}",
        ),
        # otherwise by reason, with the names the screen uses
        (
            (("text_for_hidden", NO_FACT), ("front_load", NO_FACT), ("llm_summary", "빈 요약")),
            "적용할 수 있는 수정이 없어 재측정하지 않았습니다:\n"
            f"숨은 정보를 텍스트로, 핵심 정보를 앞으로: {NO_FACT}\n상품 요약 문장: 빈 요약",
        ),
    ],
)
async def test_no_applicable_fix_says_why_nothing_was_remeasured(
    skipped: tuple[tuple[str, str], ...],
    reported: str,
    options: RunOptions,
    collect: FakeCollect,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The improvement tab is empty then: the report has to say why."""
    real = pipeline.improve_snapshot

    async def nothing_to_fix(*args: Any, **kwargs: Any) -> Any:
        target, improvement = await real(*args, **kwargs)
        skips = tuple(SkippedFix(fix_type=kind, reason=reason) for kind, reason in skipped)
        return target, improvement.model_copy(update={"fixes": (), "skipped": skips})

    monkeypatch.setattr(pipeline, "improve_snapshot", nothing_to_fix)
    outcome = await run_pipeline(URL, options, llm=FakeLlm(respond), search=None)
    assert outcome.result.comparison is None
    assert outcome.result.errors[-1] == reported


async def test_bad_urls_are_raised(monkeypatch: pytest.MonkeyPatch) -> None:
    from agent_adoption.collector import collect_page

    monkeypatch.setattr(pipeline, "collect_page", collect_page)
    with pytest.raises(InvalidUrlError):
        await run_pipeline("ftp://x", RunOptions(), llm=None, search=None)


async def test_a_broken_truth_file_is_recorded_not_overwritten(options: RunOptions) -> None:
    path = truth_path(options.truth_dir, URL)
    path.write_text("{not json", encoding="utf-8")
    outcome = await run_pipeline(URL, options, llm=FakeLlm(respond), search=None)
    assert "저장된 정답 파일을 읽지 못했습니다" in outcome.result.errors[0]
    assert outcome.result.static_check is not None and outcome.result.baseline is None
    assert path.read_text(encoding="utf-8") == "{not json"  # a person's review is never replaced


async def test_only_missing_arenas_are_built(options: RunOptions) -> None:
    first = SearchQuery(text="두유 추천해줘", search_terms="두유")
    second = SearchQuery(text="대용량 두유", search_terms="두유 24팩")
    target = truth_path(options.queries_dir, URL)
    save_model(target.parent, target.name, QuerySet(url=URL, queries=(first,)))
    search = FakeSearch((hit(1, "https://rival.example.com/p"),))
    await run_pipeline(URL, options, llm=FakeLlm(respond), search=search)
    save_model(target.parent, target.name, QuerySet(url=URL, queries=(first, second)))

    outcome = await run_pipeline(URL, options, llm=FakeLlm(respond), search=search)
    assert [call[0] for call in search.calls] == ["두유", "두유 24팩"]  # the first is reused
    assert outcome.result.baseline is not None
    assert {report.query for report in outcome.result.baseline.adoption} == {
        "두유 추천해줘",
        "대용량 두유",
    }
