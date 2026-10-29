"""Command line entry point.

agent-adoption collect URL [URL ...] [--urls-file pages.csv] [--no-render]
agent-adoption check SNAPSHOT_DIR [...] [--truth DIR] [--csv summary.csv]
agent-adoption truth SNAPSHOT_DIR [...] [--truth DIR]          (model)
agent-adoption accuracy SNAPSHOT_DIR [...] [--truth DIR]       (model)
agent-adoption analyze URL [URL ...]                           (all of the above)
agent-adoption queries SNAPSHOT_DIR [...] [--truth DIR]        (model)
agent-adoption arena SNAPSHOT_DIR [...]                        (SerpApi search, frozen)
agent-adoption adoption SNAPSHOT_DIR [...] [--trials N]        (model)
agent-adoption export-queries --out q.csv / import-queries q.csv
agent-adoption improve SNAPSHOT_DIR [...] [--fixes a,b]        (copy at <snapshot>/improved/all)
agent-adoption compare SNAPSHOT_DIR [...] [--trials N]         (model, before/after)
agent-adoption run URL [URL ...]                               (everything above, week 5)
agent-adoption effects SNAPSHOT_DIR [...]                      (each fix type alone)
agent-adoption serve [--host 127.0.0.1] [--port 8000]          (HTTP API)
agent-adoption export-review --out review.csv / import-review review.csv
agent-adoption schema

Secrets come from the environment or agent-adoption/.env (see env_file).
"""

import argparse
import asyncio
import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from agent_adoption import (
    cli_analyze,
    cli_check,
    cli_compete,
    cli_improve,
    cli_measure,
    cli_review,
    cli_run,
)
from agent_adoption.cli_check import EXIT_OK, EXIT_SOME_FAILED, EXIT_USAGE
from agent_adoption.cli_output import print_result
from agent_adoption.collector import collect_many
from agent_adoption.config import (
    AGENT_PROFILES,
    DEFAULT_PROFILE,
    CollectConfig,
    FetchConfig,
    WebFetchConfig,
)
from agent_adoption.env_file import DEFAULT_ENV_FILE, load_env_file
from agent_adoption.models import ExtractionMode, analysis_json_schema
from agent_adoption.url_files import read_urls_file

__all__ = ["EXIT_OK", "EXIT_SOME_FAILED", "EXIT_USAGE", "main"]


def run() -> int:
    """Console entry (`agent-adoption`): read `.env`, then run the command."""
    load_env_file(DEFAULT_ENV_FILE)
    return main()


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    exit_code: int = args.handler(args)
    return exit_code


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-adoption", description="AI 에이전트 관점의 상품 상세페이지 분석 도구"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    collect = commands.add_parser(
        "collect", help="URL의 원본 HTML·렌더링·스크린샷·web fetch 결과를 수집합니다."
    )
    collect.add_argument("urls", nargs="*", metavar="URL", help="상품 상세페이지 URL")
    collect.add_argument(
        "--urls-file", type=Path, help="URL 목록 파일 (URL 열이 있는 CSV 또는 한 줄에 하나)"
    )
    collect.add_argument("--out", type=Path, default=CollectConfig().out_dir, help="저장 폴더")
    collect.add_argument(
        "--profile", choices=sorted(AGENT_PROFILES), default=DEFAULT_PROFILE, help="AI User-Agent"
    )
    collect.add_argument(
        "--mode",
        choices=[mode.value for mode in ExtractionMode],
        default=WebFetchConfig().mode.value,
        help="web fetch 변환 방식",
    )
    collect.add_argument(
        "--max-chars", type=int, default=WebFetchConfig().max_chars, help="web fetch 길이 제한"
    )
    collect.add_argument("--no-render", action="store_true", help="브라우저 렌더링 생략")
    collect.add_argument("--settle-ms", type=int, help="스크롤 후 대기 시간(ms)")
    collect.add_argument(
        "--allow-private", action="store_true", help="로컬·내부망 주소 허용 (테스트 전용)"
    )
    collect.set_defaults(handler=_run_collect)

    cli_check.register(commands)
    cli_measure.register(commands)
    cli_compete.register(commands)
    cli_improve.register(commands)
    cli_run.register(commands)
    cli_analyze.register(commands)
    cli_review.register(commands)
    schema = commands.add_parser("schema", help="분석 결과 JSON Schema를 출력합니다.")
    schema.set_defaults(handler=_run_schema)
    return parser


def _run_schema(args: argparse.Namespace) -> int:
    print(json.dumps(analysis_json_schema(), ensure_ascii=False, indent=2))
    return EXIT_OK


def _run_collect(args: argparse.Namespace) -> int:
    try:
        urls = _gather_urls(args)
        config = _collect_config(args)
    except (OSError, ValueError) as exc:
        print(f"오류: {exc}")
        return EXIT_USAGE
    if not urls:
        print("수집할 URL이 없습니다. URL을 인자로 주거나 --urls-file을 지정하세요.")
        return EXIT_USAGE

    results = asyncio.run(collect_many(urls, config, on_result=print_result))
    failed = sum(1 for result in results if result.page is None)
    print(f"\n완료: {len(results) - failed}개 수집, {failed}개 실패 → {config.out_dir}")
    return EXIT_SOME_FAILED if failed else EXIT_OK


def _gather_urls(args: argparse.Namespace) -> list[str]:
    from_file = read_urls_file(args.urls_file) if args.urls_file else []
    return [*args.urls, *from_file]


def _collect_config(args: argparse.Namespace) -> CollectConfig:
    base = CollectConfig()
    render = base.render
    if args.settle_ms is not None:
        render = replace(render, settle_ms=args.settle_ms)
    return replace(
        base,
        fetch=FetchConfig(profile=args.profile),
        render=render,
        webfetch=WebFetchConfig(mode=ExtractionMode(args.mode), max_chars=args.max_chars),
        out_dir=args.out,
        allow_private=args.allow_private,
        skip_render=args.no_render,
    )
