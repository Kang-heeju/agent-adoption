from pathlib import Path
from typing import Any

import pytest

from agent_adoption import pipeline
from agent_adoption.collector import CollectedPage
from agent_adoption.config import CollectConfig, CompeteConfig, MeasureConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.models import AnalysisResult, QuerySet, SearchQuery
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
