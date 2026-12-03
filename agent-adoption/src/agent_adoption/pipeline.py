"""One URL end to end (week 5): functions 1 to 3 of the plan in one call.

collect -> ground truth (extract if missing) -> static check -> queries -> frozen
search results -> baseline (accuracy + adoption) -> improved copy (fact
invariance) -> remeasure -> paired comparison -> analysis.json

Each step records its own failure in `AnalysisResult.errors` and the steps that
do not depend on it still run: without a model the static check is the result,
without a search key there is no adoption, a copy that fails the invariance
check is not remeasured. `progress` is told each step's name as it starts (the
API shows it as job status).
"""

import functools
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from agent_adoption.browser_launch import BROWSER_ENV
from agent_adoption.checks.report import run_static_check
from agent_adoption.collector import collect_many, collect_page
from agent_adoption.compete.arena import build_arena, current_arenas, missing_queries
from agent_adoption.compete.queries import generate_queries
from agent_adoption.compete.serp import SearchError, SearchFn
from agent_adoption.config import CollectConfig, CompeteConfig, ImproveConfig, MeasureConfig
from agent_adoption.improve.apply import improve_snapshot
from agent_adoption.improve.compare import measure_set, paired_tests
from agent_adoption.improve.explain import describe_findings, no_fix_message
from agent_adoption.measure.llm import LlmClient, LlmError
from agent_adoption.measure.truth_extraction import extract_ground_truth
from agent_adoption.models import (
    AnalysisResult,
    Comparison,
    GroundTruth,
    MeasurementSet,
    PageSnapshot,
)
from agent_adoption.net_guard import Resolver
from agent_adoption.store import (
    ANALYSIS_FILE,
    DEFAULT_ARENAS_DIR,
    DEFAULT_QUERIES_DIR,
    DEFAULT_TRUTH_DIR,
    STATIC_CHECK_FILE,
    find_queries,
    find_truth,
    load_snapshot,
    save_model,
    truth_path,
)

Progress = Callable[[str], None]
STEPS = (
    "collect",
    "truth",
    "static_check",
    "competition",
    "baseline",
    "improve",
    "remeasure",
    "done",
)
_STEP_ERRORS = (OSError, ValueError, ValidationError, LlmError, SearchError)
_HTTP_ERROR = 400
TRIAL_PREFIX = "시행 "  # how accuracy and adoption record a run that failed
_REFUSALS = frozenset({401, 403, 429})  # the shop turned us away, not a missing page


@dataclass(frozen=True)
class RunOptions:
    collect: CollectConfig = field(default_factory=CollectConfig)
    truth_dir: Path = DEFAULT_TRUTH_DIR
    queries_dir: Path = DEFAULT_QUERIES_DIR
    arenas_dir: Path = DEFAULT_ARENAS_DIR
    measure: MeasureConfig = field(default_factory=MeasureConfig)
    compete: CompeteConfig = field(default_factory=CompeteConfig)
    improve: ImproveConfig = field(default_factory=ImproveConfig)
    adoption: bool = True


@dataclass(frozen=True)
class RunResult:
    directory: Path
    result: AnalysisResult


async def run_pipeline(
    url: str,
    options: RunOptions,
    *,
    llm: LlmClient | None,
    search: SearchFn | None,
    guard: Resolver | None = None,
    progress: Progress | None = None,
    run_id: str | None = None,
) -> RunResult:
    """Raises `InvalidUrlError` for a URL we must not fetch; any later failure is
    recorded in the result instead."""
    report = progress or (lambda step: None)
    errors: list[str] = []
    report("collect")
    page = await collect_page(url, options.collect, guard=guard)
    directory, snapshot = page.directory, page.snapshot
    _note_render_failure(snapshot, errors)
    report("truth")
    truth = await _truth(directory, snapshot, options, llm, errors)
    report("static_check")
    static_check = run_static_check(directory, snapshot, truth)
    save_model(directory, STATIC_CHECK_FILE, static_check)
    baseline, comparison = None, None
    if llm is not None and truth is not None:
        if options.adoption:
            report("competition")
            await _competition(snapshot, truth, options, llm, search, guard, errors)
            _note_empty_arenas(snapshot, options, errors)
        report("baseline")
        baseline = await _measure(directory, snapshot, truth, options, llm, errors, "원본")
        comparison = await _improve(
            directory, snapshot, truth, baseline, options, llm, report, errors
        )
    report("done")
    result = AnalysisResult(
        run_id=run_id or directory.name,
        url=snapshot.url,
        created_at=datetime.now(UTC),
        snapshot=snapshot,
        static_check=static_check,
        ground_truth=truth,
        baseline=baseline,
        comparison=comparison,
        errors=tuple(errors),
    )
    save_model(directory, ANALYSIS_FILE, result)
    return RunResult(directory=directory, result=result)


def _note_render_failure(snapshot: PageSnapshot, errors: list[str]) -> None:
    """The steps after it only say the truth is missing; name the cause first."""
    cause = snapshot.rendered.error if snapshot.rendered else None
    if not cause:
        return
    message = f"화면 렌더링 실패: {cause.removeprefix('렌더링 실패: ')}"
    if "has been closed" in cause:
        message += f" (브라우저가 도중에 종료됨. 관리형 Chrome이면 {BROWSER_ENV}=chromium)"
    errors.append(message)


def _refused_page(snapshot: PageSnapshot) -> str | None:
    """Why no truth can be made, when the browser itself was served an error page.

    Reading that page for facts only ends in "no usable facts", which hides the cause.
    """
    status = snapshot.rendered.status_code if snapshot.rendered else None
    if status is None or status < _HTTP_ERROR:
        return None
    what = "쇼핑몰이 접속을 막았습니다" if status in _REFUSALS else "페이지가 오류로 응답했습니다"
    return (
        f"{what} (HTTP {status}): 브라우저로 연 화면도 오류 페이지라 "
        "정답을 만들 수 없어 측정을 건너뛰었습니다."
    )


async def _truth(
    directory: Path,
    snapshot: PageSnapshot,
    options: RunOptions,
    llm: LlmClient | None,
    errors: list[str],
) -> GroundTruth | None:
    try:
        truth = find_truth(snapshot, options.truth_dir)
    except _STEP_ERRORS as exc:
        # Never extract over it: the saved file may hold a person's review.
        errors.append(f"저장된 정답 파일을 읽지 못했습니다: {exc}")
        return None
    if truth is not None:
        return truth
    refused = _refused_page(snapshot)
    if refused:
        errors.append(refused)
        return None
    if llm is None:
        errors.append("모델이 없어 정답 추출과 에이전트 측정을 건너뛰었습니다.")
        return None
    try:
        truth = await extract_ground_truth(directory, snapshot, llm, options.measure)
    except _STEP_ERRORS as exc:
        errors.append(f"정답 추출 실패: {exc}")
        return None
    target = truth_path(options.truth_dir, snapshot.url)
    save_model(target.parent, target.name, truth)
    return truth


def _note_empty_arenas(snapshot: PageSnapshot, options: RunOptions, errors: list[str]) -> None:
    """A search that found no page to compare against: adoption is not measured for it."""
    arenas = current_arenas(options.arenas_dir, snapshot.url, options.queries_dir)
    for _, arena in arenas:
        if not arena.competitors:
            errors.append(
                "검색 결과에서 비교할 경쟁 페이지를 찾지 못해 채택률을 재지 않았습니다 "
                f"(질의: {arena.query})."
            )


async def _competition(
    snapshot: PageSnapshot,
    truth: GroundTruth,
    options: RunOptions,
    llm: LlmClient,
    search: SearchFn | None,
    guard: Resolver | None,
    errors: list[str],
) -> None:
    """Queries and frozen search results, building only what does not exist yet."""
    try:
        query_set = find_queries(snapshot.url, options.queries_dir)
        if query_set is None and search is not None:
            query_set = await generate_queries(truth, llm, options.compete)
            target = truth_path(options.queries_dir, snapshot.url)
            save_model(target.parent, target.name, query_set)
        missing = (
            missing_queries(options.arenas_dir, snapshot.url, query_set.queries)
            if query_set is not None
            else None
        )
        if missing == []:
            return
        if search is None:
            errors.append("SERPAPI_API_KEY가 없어 채택률 측정을 건너뛰었습니다.")
            return
        collect = functools.partial(collect_many, guard=guard)  # result URLs are web input too
        for query in missing or ():
            await build_arena(
                snapshot.url,
                query,
                options.arenas_dir,
                search=search,
                config=options.compete,
                collect=collect,
                collect_config=options.collect,
            )
    except _STEP_ERRORS as exc:
        errors.append(f"검색 결과 준비 실패: {exc}")


async def _measure(
    directory: Path,
    snapshot: PageSnapshot,
    truth: GroundTruth,
    options: RunOptions,
    llm: LlmClient,
    errors: list[str],
    which: str,
) -> MeasurementSet | None:
    arenas = options.arenas_dir if options.adoption else None
    try:
        measured = await measure_set(
            directory,
            snapshot,
            truth,
            llm,
            arenas,
            options.measure,
            options.compete,
            options.queries_dir,
        )
    except _STEP_ERRORS as exc:
        errors.append(f"측정 실패: {exc}")
        return None
    _note_failed_trials(measured, which, errors)
    return measured


def _note_failed_trials(measured: MeasurementSet, which: str, errors: list[str]) -> None:
    """Runs the model failed are left out of the rates: say so where it is read first."""
    reports = (
        ("인지 정확도", measured.accuracy.errors if measured.accuracy else ()),
        *(("채택률", report.errors) for report in measured.adoption),
    )
    for name, failures in reports:
        failed = [failure for failure in failures if failure.startswith(TRIAL_PREFIX)]
        if failed:
            errors.append(
                f"{which} {name} 측정에서 시행 {len(failed)}회가 실패해 그만큼 빼고 계산했습니다 "
                f"({failed[0]})."
            )


async def _improve(
    directory: Path,
    snapshot: PageSnapshot,
    truth: GroundTruth,
    baseline: MeasurementSet | None,
    options: RunOptions,
    llm: LlmClient,
    report: Progress,
    errors: list[str],
) -> Comparison | None:
    report("improve")
    try:
        target, improvement = await improve_snapshot(
            directory, snapshot, truth, llm=llm, config=options.improve
        )
    except _STEP_ERRORS as exc:
        errors.append(f"개선 사본 생성 실패: {exc}")
        return None
    if not improvement.invariance.passed:
        found = describe_findings(improvement.invariance)
        errors.append(
            "개선 사본이 사실 불변 검사를 통과하지 못해 재측정하지 않았습니다"
            + (f": {found}" if found else ".")
        )
        return None
    if not improvement.fixes:
        errors.append(no_fix_message(improvement.skipped))
        return None
    if baseline is None:
        return None
    report("remeasure")
    after = await _measure(target, load_snapshot(target), truth, options, llm, errors, "개선 사본")
    if after is None:
        return None
    return Comparison(
        before=baseline, after=after, improvement=improvement, tests=paired_tests(baseline, after)
    )
