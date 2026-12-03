"""`truth` and `accuracy`: the language-model steps, page by page over snapshots.

Both call a model through a backend: `max` (default) runs on the local Claude
Code login and its subscription, `api` needs ANTHROPIC_API_KEY, `openrouter`
(other vendors' models, named with --model) needs OPENROUTER_API_KEY. Existing ground
truth is never overwritten unless asked, so reviewed truth and money already
spent are not lost by a re-run.
"""

import argparse
import asyncio
import os
from pathlib import Path

from pydantic import ValidationError

from agent_adoption.config import MeasureConfig
from agent_adoption.measure.accuracy import measure_accuracy
from agent_adoption.measure.claude_code_llm import ClaudeCodeLlm
from agent_adoption.measure.llm import AnthropicLlm, LlmClient, LlmError
from agent_adoption.measure.openrouter_llm import KEY_ENV as OPENROUTER_KEY_ENV
from agent_adoption.measure.openrouter_llm import OpenRouterLlm
from agent_adoption.measure.truth_extraction import extract_ground_truth
from agent_adoption.measure_output import describe_accuracy, describe_truth, total_cost
from agent_adoption.models import LlmUsage
from agent_adoption.store import (
    ACCURACY_FILE,
    DEFAULT_TRUTH_DIR,
    find_snapshot_dirs,
    find_truth,
    load_snapshot,
    save_model,
    truth_path,
)

EXIT_OK = 0
EXIT_SOME_FAILED = 1
EXIT_USAGE = 2
API_KEY_ENV = "ANTHROPIC_API_KEY"
BACKENDS = ("max", "api", "openrouter")
DEFAULT_BACKEND = "max"
_PAGE_ERRORS = (OSError, ValueError, ValidationError, LlmError)


def make_llm(backend: str = DEFAULT_BACKEND) -> LlmClient | None:
    """The real model client, or None when the `api` backend has no API key.

    `openrouter` without its key stops the command with a message that names the key:
    callers' "no key" text is about ANTHROPIC_API_KEY.
    """
    if backend == "max":
        return ClaudeCodeLlm()
    if backend == "openrouter":
        key = os.environ.get(OPENROUTER_KEY_ENV)
        if not key:
            raise SystemExit(f"{OPENROUTER_KEY_ENV}가 없습니다 (.env 또는 환경변수에 넣으세요).")
        return OpenRouterLlm(key)
    return AnthropicLlm() if os.environ.get(API_KEY_ENV) else None


def add_backend_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--backend",
        choices=BACKENDS,
        default=DEFAULT_BACKEND,
        help=(
            "모델 호출 경로: max = Claude Code 로그인(구독), api = ANTHROPIC_API_KEY, "
            "openrouter = OPENROUTER_API_KEY로 다른 회사 모델 (기본: max)"
        ),
    )


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    truth = commands.add_parser(
        "truth", help="렌더링 텍스트·스크린샷에서 정답을 추출합니다 (상위 모델, 유료)."
    )
    _add_common(truth, MeasureConfig().truth_model)
    truth.add_argument("--overwrite", action="store_true", help="이미 있는 정답도 다시 추출")
    truth.set_defaults(handler=_run_truth)

    accuracy = commands.add_parser(
        "accuracy", help="web fetch 결과만 보고 정답 질문에 답하게 해 채점합니다 (유료)."
    )
    _add_common(accuracy, MeasureConfig().answer_model)
    accuracy.add_argument("--trials", type=int, default=MeasureConfig().trials, help="반복 횟수")
    accuracy.set_defaults(handler=_run_accuracy)


def _add_common(parser: argparse.ArgumentParser, default_model: str) -> None:
    parser.add_argument(
        "paths", nargs="+", type=Path, metavar="PATH", help="스냅샷 폴더, URL 폴더, 또는 수집 루트"
    )
    parser.add_argument(
        "--truth", type=Path, default=DEFAULT_TRUTH_DIR, help="정답 폴더 (<스냅샷 키>.json)"
    )
    parser.add_argument("--model", default=default_model, help="사용할 모델")
    add_backend_argument(parser)


def _run_truth(args: argparse.Namespace) -> int:
    llm = make_llm(args.backend)
    if llm is None:
        return _missing_key()
    config = MeasureConfig(truth_model=args.model)
    return asyncio.run(_truth_pages(args.paths, args.truth, config, llm, args.overwrite))


def _run_accuracy(args: argparse.Namespace) -> int:
    llm = make_llm(args.backend)
    if llm is None:
        return _missing_key()
    config = MeasureConfig(answer_model=args.model, trials=args.trials)
    return asyncio.run(_accuracy_pages(args.paths, args.truth, config, llm))


def _missing_key() -> int:
    print(
        f"{API_KEY_ENV} 환경변수가 없습니다. Claude Console에서 키를 만들어 설정하거나 "
        "--backend max로 Claude Code 로그인을 쓰세요."
    )
    return EXIT_USAGE


async def _truth_pages(
    paths: list[Path], truth_dir: Path, config: MeasureConfig, llm: LlmClient, overwrite: bool
) -> int:
    directories = snapshot_dirs(paths)
    usages: list[LlmUsage | None] = []
    failed = 0
    for index, directory in enumerate(directories, start=1):
        print(f"\n[{index}/{len(directories)}] {directory}")
        try:
            snapshot = load_snapshot(directory)
            target = truth_path(truth_dir, snapshot.url)
            if target.exists() and not overwrite:
                print(f"  건너뜀     : 정답이 이미 있습니다 ({target}). --overwrite로 다시 추출")
                continue
            truth = await extract_ground_truth(directory, snapshot, llm, config)
            save_model(target.parent, target.name, truth)
        except _PAGE_ERRORS as exc:
            failed += 1
            usages.append(exc.usage if isinstance(exc, LlmError) else None)
            print(f"  실패       : {exc}")
            continue
        usages.append(truth.usage)
        for line in describe_truth(truth):
            print(f"  {line}")
        print(f"  저장 위치  : {target}")
    return finish(len(directories), failed, usages)


async def _accuracy_pages(
    paths: list[Path], truth_source: Path, config: MeasureConfig, llm: LlmClient
) -> int:
    directories = snapshot_dirs(paths)
    usages: list[LlmUsage | None] = []
    failed = 0
    for index, directory in enumerate(directories, start=1):
        print(f"\n[{index}/{len(directories)}] {directory}")
        try:
            snapshot = load_snapshot(directory)
            truth = find_truth(snapshot, truth_source)
            if truth is None:
                raise ValueError(f"정답이 없습니다 ({truth_source}). truth 명령을 먼저 실행하세요.")
            report = await measure_accuracy(directory, snapshot, truth, llm, config)
            saved = save_model(directory, ACCURACY_FILE, report)
        except _PAGE_ERRORS as exc:
            failed += 1
            print(f"  실패       : {exc}")
            continue
        usages.append(report.usage)
        for line in describe_accuracy(report):
            print(f"  {line}")
        print(f"  저장 위치  : {saved}")
    return finish(len(directories), failed, usages)


def snapshot_dirs(paths: list[Path]) -> list[Path]:
    directories = [directory for path in paths for directory in find_snapshot_dirs(path)]
    if not directories:
        print("스냅샷을 찾지 못했습니다. collect로 수집한 폴더를 지정하세요.")
    return directories


def finish(total: int, failed: int, usages: list[LlmUsage | None]) -> int:
    if total == 0:
        return EXIT_USAGE
    print(f"\n완료: {total - failed}개 처리, {failed}개 실패 · 비용 {total_cost(usages)}")
    return EXIT_SOME_FAILED if failed else EXIT_OK
