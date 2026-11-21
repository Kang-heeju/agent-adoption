"""`improve` and `compare`: improved copies and before/after remeasurement (week 4).

improve : static check + ground truth -> fixes on a copy (<snapshot>/improved/all/)
compare : the same measurements on the original and the copy, paired -> comparison.json
"""

import argparse
import asyncio
from dataclasses import dataclass, replace
from pathlib import Path

from pydantic import ValidationError

from agent_adoption.cli_measure import (
    EXIT_USAGE,
    add_backend_argument,
    finish,
    make_llm,
    snapshot_dirs,
)
from agent_adoption.compete_output import describe_adoption
from agent_adoption.config import CompeteConfig, ImproveConfig, MeasureConfig
from agent_adoption.improve.apply import improve_snapshot
from agent_adoption.improve.compare import compare_snapshot
from agent_adoption.improve_output import describe_comparison, describe_improvement
from agent_adoption.measure.llm import LlmClient, LlmError
from agent_adoption.measure_output import describe_accuracy
from agent_adoption.models import FixType, GroundTruth, LlmUsage, MeasurementSet, PageSnapshot
from agent_adoption.store import (
    DEFAULT_ARENAS_DIR,
    DEFAULT_QUERIES_DIR,
    DEFAULT_TRUTH_DIR,
    find_truth,
    load_snapshot,
    save_model,
)

COMPARISON_FILE = "comparison.json"
_PAGE_ERRORS = (OSError, ValueError, ValidationError, LlmError)


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    improve = commands.add_parser(
        "improve", help="정적 검사 결과로 수정안을 만들어 페이지 사본에 적용합니다."
    )
    _add_common(improve)
    improve.add_argument(
        "--fixes",
        default=",".join(FixType),
        help=f"적용할 수정 (쉼표로 구분): {', '.join(FixType)}",
    )
    improve.add_argument("--no-llm", action="store_true", help="LLM 요약 문장 없이 템플릿만")
    improve.set_defaults(handler=_run_improve)

    compare = commands.add_parser(
        "compare", help="원본과 개선 사본을 같은 조건으로 측정해 짝지어 비교합니다 (유료)."
    )
    _add_common(compare)
    compare.add_argument("--arenas", type=Path, default=DEFAULT_ARENAS_DIR, help="검색 결과 폴더")
    compare.add_argument("--queries", type=Path, default=DEFAULT_QUERIES_DIR, help="질의 폴더")
    compare.add_argument("--trials", type=int, default=3, help="인지 정확도 반복 횟수")
    compare.add_argument("--adoption-trials", type=int, default=6, help="채택률 반복 횟수")
    compare.add_argument("--no-adoption", action="store_true", help="채택률은 재지 않음")
    compare.add_argument(
        "--model", help="답변·쇼핑 에이전트 모델을 바꿔서 잼 (예: 중급 모델 claude-sonnet-5-5)"
    )
    compare.add_argument(
        "--save-as",
        default=COMPARISON_FILE,
        metavar="NAME.json",
        help="결과 파일 이름 (다른 모델로 잴 때 본실험 결과를 덮어쓰지 않게)",
    )
    compare.set_defaults(handler=_run_compare)


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "paths", nargs="+", type=Path, metavar="PATH", help="스냅샷 폴더, URL 폴더, 또는 수집 루트"
    )
    parser.add_argument("--truth", type=Path, default=DEFAULT_TRUTH_DIR, help="정답 폴더")
    add_backend_argument(parser)


def parse_fixes(text: str) -> tuple[FixType, ...]:
    try:
        return tuple(FixType(name.strip()) for name in text.split(",") if name.strip())
    except ValueError:
        raise ValueError(f"알 수 없는 수정: {text} (가능: {', '.join(FixType)})") from None


def _run_improve(args: argparse.Namespace) -> int:
    try:
        wanted = parse_fixes(args.fixes)
    except ValueError as exc:
        print(f"오류: {exc}")
        return EXIT_USAGE
    llm = None if args.no_llm else make_llm(args.backend)
    return asyncio.run(_improve_pages(args.paths, args.truth, wanted, llm))


async def _improve_pages(
    paths: list[Path], truth_dir: Path, wanted: tuple[FixType, ...], llm: LlmClient | None
) -> int:
    directories = snapshot_dirs(paths)
    usages: list[LlmUsage | None] = []
    failed = 0
    for index, directory in enumerate(directories, start=1):
        print(f"\n[{index}/{len(directories)}] {directory}")
        try:
            snapshot, truth = _snapshot_and_truth(directory, truth_dir)
            target, improvement = await improve_snapshot(
                directory, snapshot, truth, wanted=wanted, llm=llm, config=ImproveConfig()
            )
        except _PAGE_ERRORS as exc:
            failed += 1
            print(f"  실패       : {exc}")
            continue
        usages.append(improvement.usage)
        failed += 0 if improvement.invariance.passed else 1
        for line in describe_improvement(improvement):
            print(f"  {line}")
        print(f"  저장 위치  : {target}")
    return finish(len(directories), failed, usages)


def _run_compare(args: argparse.Namespace) -> int:
    llm = make_llm(args.backend)
    if llm is None:
        print("ANTHROPIC_API_KEY가 없습니다. --backend max로 Claude Code 로그인을 쓰세요.")
        return EXIT_USAGE
    if not _plain_json_name(args.save_as):
        print(f"--save-as는 폴더 없이 .json으로 끝나는 파일 이름이어야 합니다: {args.save_as}")
        return EXIT_USAGE
    measure = MeasureConfig(trials=args.trials)
    compete = CompeteConfig(trials=args.adoption_trials)
    if args.model:
        measure = replace(measure, answer_model=args.model)
        compete = replace(compete, agent_model=args.model)
    arenas = None if args.no_adoption else args.arenas
    sources = _Sources(truth=args.truth, arenas=arenas, queries=args.queries, save_as=args.save_as)
    return asyncio.run(_compare_pages(args.paths, sources, measure, compete, llm))


def _plain_json_name(name: str) -> bool:
    return Path(name).name == name and name.endswith(".json") and len(name) > len(".json")


@dataclass(frozen=True)
class _Sources:
    truth: Path
    arenas: Path | None  # None: no adoption
    queries: Path
    save_as: str = COMPARISON_FILE


async def _compare_pages(
    paths: list[Path],
    sources: _Sources,
    measure: MeasureConfig,
    compete: CompeteConfig,
    llm: LlmClient,
) -> int:
    directories = snapshot_dirs(paths)
    usages: list[LlmUsage | None] = []
    failed = 0
    for index, directory in enumerate(directories, start=1):
        print(f"\n[{index}/{len(directories)}] {directory}")
        try:
            snapshot, truth = _snapshot_and_truth(directory, sources.truth)
            comparison = await compare_snapshot(
                directory,
                snapshot,
                truth,
                llm,
                arenas_root=sources.arenas,
                measure=measure,
                compete=compete,
                queries_dir=sources.queries,
            )
            saved = save_model(directory, sources.save_as, comparison)
        except (*_PAGE_ERRORS, FileNotFoundError) as exc:
            failed += 1
            print(f"  실패       : {exc}")
            continue
        for label, measured in (("수정 전", comparison.before), ("수정 후", comparison.after)):
            usages.extend(_usages(measured))
            print(f"  --- {label}")
            for line in describe_set(measured):
                print(f"  {line}")
        for line in describe_comparison(comparison):
            print(f"  {line}")
        if not any(test.pairs for test in comparison.tests):
            failed += 1
            print("  실패       : 짝지을 수 있는 측정 결과가 없습니다 (위 오류 참고).")
        print(f"  저장 위치  : {saved}")
    return finish(len(directories), failed, usages)


def _snapshot_and_truth(directory: Path, truth_dir: Path) -> tuple[PageSnapshot, GroundTruth]:
    snapshot = load_snapshot(directory)
    truth = find_truth(snapshot, truth_dir)
    if truth is None:
        raise ValueError(f"정답이 없습니다 ({truth_dir}). truth 명령을 먼저 실행하세요.")
    return snapshot, truth


def describe_set(measured: MeasurementSet) -> list[str]:
    """One line per measurement, plus every recorded error (failed model calls)."""
    lines: list[str] = []
    if measured.accuracy is not None:
        lines.extend(describe_accuracy(measured.accuracy)[:1])
        lines.extend(f"  오류: {error}" for error in measured.accuracy.errors)
    for report in measured.adoption:
        lines.extend(describe_adoption(report)[:1])
        lines.extend(f"  오류: {error}" for error in report.errors)
    return lines


def _usages(measured: MeasurementSet) -> list[LlmUsage | None]:
    accuracy = [measured.accuracy.usage] if measured.accuracy else []
    return [*accuracy, *(report.usage for report in measured.adoption)]
