"""`run`, `effects`, `serve`: the integrated pipeline (week 5).

run     : URL -> everything (collect ... remeasure) -> analysis.json
effects : each fix type alone, measured by accuracy -> effects.json
serve   : the HTTP API (api/app.py) on uvicorn
"""

import argparse
import asyncio
import os
import re
import sys
from dataclasses import replace
from pathlib import Path

from pydantic import ValidationError

from agent_adoption.check_output import describe_report
from agent_adoption.cli_improve import describe_set
from agent_adoption.cli_measure import (
    EXIT_OK,
    EXIT_SOME_FAILED,
    EXIT_USAGE,
    add_backend_argument,
    finish,
    make_llm,
    snapshot_dirs,
)
from agent_adoption.compete.serp import SERPAPI_KEY_ENV, SearchFn, SerpApiSearch
from agent_adoption.config import CollectConfig, CompeteConfig, MeasureConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.improve.effects import fix_effects
from agent_adoption.improve_output import describe_comparison, describe_improvement, describe_test
from agent_adoption.measure.llm import LlmClient, LlmError
from agent_adoption.models import AnalysisResult, EffectsReport, LlmUsage
from agent_adoption.pipeline import Progress, RunOptions, RunResult, run_pipeline
from agent_adoption.store import (
    DEFAULT_ARENAS_DIR,
    DEFAULT_QUERIES_DIR,
    DEFAULT_TRUTH_DIR,
    find_truth,
    load_snapshot,
    save_model,
)

EFFECTS_FILE = "effects.json"
ACCESS_TOKEN_ENV = "AGENT_ADOPTION_API_TOKEN"  # serve: the code web clients must send
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
ACCESS_TOKEN_SHAPE = re.compile(r"[\x21-\x7e]+")  # the screen accepts the same: ASCII, no spaces
# The web UI built by `bun run build` in the repo's frontend/ (served by `serve` when present).
DEFAULT_UI_DIR = Path(__file__).resolve().parents[3] / "frontend" / "dist"


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    run = commands.add_parser("run", help="URL 하나로 수집부터 개선·재측정까지 모두 실행합니다.")
    run.add_argument("urls", nargs="+", metavar="URL", help="상품 상세페이지 URL")
    _add_run_options(run)
    run.set_defaults(handler=_run_run)

    effects = commands.add_parser(
        "effects", help="수정 유형을 하나씩 적용해 인지 정확도 효과를 잽니다 (유료)."
    )
    effects.add_argument("paths", nargs="+", type=Path, metavar="PATH", help="스냅샷 폴더")
    effects.add_argument("--truth", type=Path, default=DEFAULT_TRUTH_DIR, help="정답 폴더")
    effects.add_argument("--trials", type=int, default=3, help="인지 정확도 반복 횟수")
    add_backend_argument(effects)
    effects.set_defaults(handler=_run_effects)

    serve = commands.add_parser("serve", help="웹 API 서버를 띄웁니다 (FastAPI).")
    serve.add_argument("--host", default="127.0.0.1", help="듣는 주소 (기본: 이 PC만)")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument(
        "--ui", type=Path, default=DEFAULT_UI_DIR, help="빌드한 웹 화면 폴더 (기본: frontend/dist)"
    )
    _add_run_options(serve, with_urls=False)
    serve.set_defaults(handler=_run_serve)


def _add_run_options(parser: argparse.ArgumentParser, *, with_urls: bool = True) -> None:
    parser.add_argument("--out", type=Path, default=CollectConfig().out_dir, help="수집 폴더")
    parser.add_argument("--truth", type=Path, default=DEFAULT_TRUTH_DIR, help="정답 폴더")
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES_DIR, help="질의 폴더")
    parser.add_argument("--arenas", type=Path, default=DEFAULT_ARENAS_DIR, help="검색 결과 폴더")
    parser.add_argument("--trials", type=int, default=3, help="인지 정확도 반복 횟수")
    parser.add_argument("--adoption-trials", type=int, default=6, help="채택률 반복 횟수")
    parser.add_argument("--no-adoption", action="store_true", help="채택률은 재지 않음")
    if with_urls:
        parser.add_argument(
            "--allow-private", action="store_true", help="로컬·내부망 주소 허용 (테스트 전용)"
        )
    add_backend_argument(parser)


def run_options(args: argparse.Namespace) -> RunOptions:
    collect = replace(
        CollectConfig(), out_dir=args.out, allow_private=getattr(args, "allow_private", False)
    )
    return RunOptions(
        collect=collect,
        truth_dir=args.truth,
        queries_dir=args.queries,
        arenas_dir=args.arenas,
        measure=MeasureConfig(trials=args.trials),
        compete=CompeteConfig(trials=args.adoption_trials),
        adoption=not args.no_adoption,
    )


def make_search() -> SearchFn | None:
    key = os.environ.get(SERPAPI_KEY_ENV)
    return SerpApiSearch(key) if key else None


def _run_run(args: argparse.Namespace) -> int:
    options = run_options(args)
    llm, search = make_llm(args.backend), make_search()
    return asyncio.run(_run_urls(args.urls, options, llm, search))


async def _run_urls(
    urls: list[str], options: RunOptions, llm: LlmClient | None, search: SearchFn | None
) -> int:
    failed = 0
    for index, url in enumerate(urls, start=1):
        print(f"\n[{index}/{len(urls)}] {url}")
        try:
            outcome = await run_pipeline(url, options, llm=llm, search=search, progress=_print_step)
        except (InvalidUrlError, OSError, ValueError) as exc:  # ValueError: bad saved file
            failed += 1
            print(f"  실패       : {exc}")
            continue
        for line in describe_run(outcome):
            print(f"  {line}")
    print(f"\n완료: {len(urls) - failed}개 분석, {failed}개 실패")
    return EXIT_SOME_FAILED if failed else EXIT_OK


def _print_step(step: str) -> None:
    print(f"  · {step}")


def describe_run(outcome: RunResult) -> list[str]:
    result: AnalysisResult = outcome.result
    lines = describe_report(result.static_check)[:1] if result.static_check else []
    if result.baseline is not None:
        lines.extend(describe_set(result.baseline))
    if result.comparison is not None:
        lines.extend(describe_improvement(result.comparison.improvement)[:1])
        lines.extend(describe_comparison(result.comparison))
    lines.extend(f"참고: {error}" for error in result.errors)
    lines.append(f"저장 위치  : {outcome.directory}")
    return lines


def _run_effects(args: argparse.Namespace) -> int:
    llm = make_llm(args.backend)
    if llm is None:
        print("ANTHROPIC_API_KEY가 없습니다. --backend max로 Claude Code 로그인을 쓰세요.")
        return EXIT_USAGE
    measure = MeasureConfig(trials=args.trials)
    return asyncio.run(_effects_pages(args.paths, args.truth, measure, llm))


async def _effects_pages(
    paths: list[Path], truth_dir: Path, measure: MeasureConfig, llm: LlmClient
) -> int:
    directories = snapshot_dirs(paths)
    usages: list[LlmUsage | None] = []
    failed = 0
    for index, directory in enumerate(directories, start=1):
        print(f"\n[{index}/{len(directories)}] {directory}")
        try:
            snapshot = load_snapshot(directory)
            truth = find_truth(snapshot, truth_dir)
            if truth is None:
                raise ValueError(f"정답이 없습니다 ({truth_dir}).")
            report = await fix_effects(directory, snapshot, truth, llm, measure)
            saved = save_model(directory, EFFECTS_FILE, report)
        except (OSError, ValueError, ValidationError, LlmError) as exc:
            failed += 1
            print(f"  실패       : {exc}")
            continue
        usages.append(report.usage)
        for line in describe_effects(report):
            print(f"  {line}")
        print(f"  저장 위치  : {saved}")
    return finish(len(directories), failed, usages)


def describe_effects(report: EffectsReport) -> list[str]:
    lines = []
    for effect in report.effects:
        if effect.accuracy is None:
            lines.append(f"[{effect.fix_type}] 적용 안 함: {effect.note}")
        else:
            lines.append(f"[{effect.fix_type}] {describe_test(effect.accuracy)}")
    return lines


def _run_serve(args: argparse.Namespace) -> int:
    import logging

    import uvicorn

    # Stripped like the code a request carries, so what is set here is what matches.
    access_token = (os.environ.get(ACCESS_TOKEN_ENV) or "").strip() or None
    if access_token is None and args.host not in LOOPBACK_HOSTS:
        print(
            f"다른 PC에서 접속할 수 있는 주소({args.host})로 열려면 접근 코드가 필요합니다: "
            f"환경변수나 .env에 {ACCESS_TOKEN_ENV}를 넣으세요.",
            file=sys.stderr,
        )
        return EXIT_USAGE
    if access_token is not None and not ACCESS_TOKEN_SHAPE.fullmatch(access_token):
        print(
            f"{ACCESS_TOKEN_ENV}는 공백 없이 영문·숫자·기호로만 정하세요 (HTTP 헤더로 보냄).",
            file=sys.stderr,
        )
        return EXIT_USAGE

    logging.basicConfig(level=logging.INFO)  # failed jobs log their details here
    # httpx logs every request URL at INFO; the search request carries the API key in it.
    logging.getLogger("httpx").setLevel(logging.WARNING)

    from agent_adoption.api.app import create_app
    from agent_adoption.net_guard import system_resolver

    options = run_options(args)
    llm, search = make_llm(args.backend), make_search()

    async def runner(url: str, progress: Progress, run_id: str) -> RunResult:
        return await run_pipeline(
            url,
            options,
            llm=llm,
            search=search,
            guard=system_resolver,
            progress=progress,
            run_id=run_id,
        )

    ui_dir = args.ui if (args.ui / "index.html").is_file() else None
    if ui_dir is None:
        print(f"빌드한 웹 화면이 없어 API만 엽니다 ({args.ui}). 화면은 frontend에서 bun run build.")
    else:
        print(f"웹 화면도 같이 엽니다: http://{args.host}:{args.port}/ ({ui_dir})")
    app = create_app(runner, access_token=access_token, ui_dir=ui_dir)
    uvicorn.run(app, host=args.host, port=args.port)
    return EXIT_OK
