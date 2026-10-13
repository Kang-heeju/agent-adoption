"""`analyze`: one URL end to end into analysis.json (the week 2 milestone)."""

import argparse
import asyncio
from dataclasses import replace
from pathlib import Path

from pydantic import ValidationError

from agent_adoption.check_output import describe_report
from agent_adoption.cli_measure import add_backend_argument, make_llm
from agent_adoption.cli_output import print_result
from agent_adoption.collector import collect_many
from agent_adoption.config import CollectConfig, MeasureConfig
from agent_adoption.measure.analysis import analyze_page
from agent_adoption.measure.llm import LlmClient
from agent_adoption.measure_output import describe_accuracy, describe_truth, total_cost
from agent_adoption.models import AnalysisResult
from agent_adoption.store import ANALYSIS_FILE, DEFAULT_TRUTH_DIR

EXIT_OK = 0
EXIT_SOME_FAILED = 1


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    analyze = commands.add_parser(
        "analyze", help="수집 → 정답 → 정적 검사 → 인지 정확도를 한 번에 실행합니다."
    )
    analyze.add_argument("urls", nargs="+", metavar="URL", help="상품 상세페이지 URL")
    analyze.add_argument("--out", type=Path, default=CollectConfig().out_dir, help="저장 폴더")
    analyze.add_argument("--truth", type=Path, default=DEFAULT_TRUTH_DIR, help="정답 폴더")
    analyze.add_argument(
        "--allow-private", action="store_true", help="로컬·내부망 주소 허용 (테스트 전용)"
    )
    add_backend_argument(analyze)
    analyze.set_defaults(handler=_run_analyze)


def _run_analyze(args: argparse.Namespace) -> int:
    config = replace(CollectConfig(), out_dir=args.out, allow_private=args.allow_private)
    return asyncio.run(
        _analyze(args.urls, config, args.truth, MeasureConfig(), make_llm(args.backend))
    )


async def _analyze(
    urls: list[str],
    config: CollectConfig,
    truth_dir: Path,
    measure: MeasureConfig,
    llm: LlmClient | None,
) -> int:
    collected = await collect_many(urls, config, on_result=print_result)
    results = []
    for item in collected:
        if item.page is None:
            continue
        print(f"\n분석: {item.url}")
        try:
            result = await analyze_page(
                item.page.directory, item.page.snapshot, truth_dir, measure, llm
            )
        except (OSError, ValueError, ValidationError) as exc:
            print(f"  실패       : {exc}")
            continue
        _print_analysis(result)
        print(f"  저장 위치  : {item.page.directory / ANALYSIS_FILE}")
        results.append(result)
    usages = [
        usage
        for result in results
        for usage in (
            result.ground_truth.usage if result.ground_truth else None,
            result.baseline.accuracy.usage
            if result.baseline and result.baseline.accuracy
            else None,
        )
    ]
    failed = len(urls) - len(results)
    print(f"\n완료: {len(results)}개 분석, {failed}개 실패 · 비용 {total_cost(usages)}")
    return EXIT_SOME_FAILED if failed else EXIT_OK


def _print_analysis(result: AnalysisResult) -> None:
    lines: list[str] = []
    if result.static_check is not None:
        lines.extend(describe_report(result.static_check))
    if result.ground_truth is not None:
        lines.extend(describe_truth(result.ground_truth))
    if result.baseline is not None and result.baseline.accuracy is not None:
        lines.extend(describe_accuracy(result.baseline.accuracy))
    lines.extend(f"참고: {error}" for error in result.errors)
    for line in lines:
        print(f"  {line}")
