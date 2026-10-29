"""`queries`, `export-queries`, `import-queries`, `arena`, `adoption`: competition (week 3).

queries  : ground truth -> shopper queries (model), saved per URL in --queries
arena    : each query -> SerpApi search -> competitors collected and frozen (SERPAPI_API_KEY)
adoption : each frozen arena -> shopping agent runs -> adoption.json in the snapshot
"""

import argparse
import asyncio
import os
from dataclasses import replace
from pathlib import Path

from pydantic import ValidationError

from agent_adoption.cli_measure import (
    EXIT_OK,
    EXIT_USAGE,
    add_backend_argument,
    finish,
    make_llm,
    snapshot_dirs,
)
from agent_adoption.compete.adoption import measure_adoption
from agent_adoption.compete.arena import ArenaExistsError, build_arena, current_arenas
from agent_adoption.compete.listings import competitor_listings, target_listing
from agent_adoption.compete.queries import generate_queries
from agent_adoption.compete.query_sheet import export_queries, import_queries
from agent_adoption.compete.serp import SERPAPI_KEY_ENV, SearchError, SerpApiSearch
from agent_adoption.compete_output import describe_adoption, describe_arena, describe_queries
from agent_adoption.config import CompeteConfig
from agent_adoption.measure.llm import LlmClient, LlmError
from agent_adoption.models import AdoptionReport, LlmUsage, MeasurementSet, SearchQuery
from agent_adoption.store import (
    ADOPTION_FILE,
    DEFAULT_ARENAS_DIR,
    DEFAULT_QUERIES_DIR,
    DEFAULT_TRUTH_DIR,
    find_queries,
    find_truth,
    load_snapshot,
    save_model,
    truth_path,
)
from agent_adoption.url_files import read_urls_file

_PAGE_ERRORS = (OSError, ValueError, ValidationError, LlmError, SearchError)


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    defaults = CompeteConfig()
    queries = commands.add_parser("queries", help="정답으로 쇼핑 질의를 만듭니다 (모델, 유료).")
    _add_paths(queries)
    queries.add_argument("--truth", type=Path, default=DEFAULT_TRUTH_DIR, help="정답 폴더")
    queries.add_argument("--count", type=int, default=defaults.queries_per_page, help="질의 수")
    queries.add_argument("--model", default=defaults.query_model, help="사용할 모델")
    queries.add_argument("--overwrite", action="store_true", help="이미 있는 질의도 다시 생성")
    add_backend_argument(queries)
    queries.set_defaults(handler=_run_queries)

    export = commands.add_parser("export-queries", help="질의 검수 시트용 CSV를 만듭니다.")
    export.add_argument("--queries", type=Path, default=DEFAULT_QUERIES_DIR, help="질의 폴더")
    export.add_argument("--out", type=Path, required=True, help="CSV 저장 경로")
    export.add_argument("--urls-file", type=Path, help="페이지 번호와 순서를 정할 URL 목록")
    export.set_defaults(handler=_run_export)

    imported = commands.add_parser("import-queries", help="검수한 질의 시트를 반영합니다.")
    imported.add_argument("sheet", type=Path, help="검수 결과 CSV")
    imported.add_argument("--queries", type=Path, default=DEFAULT_QUERIES_DIR, help="질의 폴더")
    imported.set_defaults(handler=_run_import)

    arena = commands.add_parser(
        "arena", help="질의마다 실제 검색 결과를 받아 경쟁 페이지를 수집·고정합니다 (SerpApi)."
    )
    _add_paths(arena)
    arena.add_argument("--results", type=int, default=defaults.results, help="경쟁 페이지 수")
    arena.add_argument("--overwrite", action="store_true", help="고정된 검색 결과를 다시 받음")
    arena.set_defaults(handler=_run_arena)

    adoption = commands.add_parser(
        "adoption", help="고정된 검색 결과로 쇼핑 에이전트의 채택률을 잽니다 (모델, 유료)."
    )
    _add_paths(adoption)
    adoption.add_argument("--trials", type=int, default=defaults.trials, help="반복 횟수")
    adoption.add_argument("--model", default=defaults.agent_model, help="에이전트 모델")
    adoption.add_argument(
        "--max-fetches", type=int, default=defaults.max_fetches, help="시행당 열람 한도"
    )
    add_backend_argument(adoption)
    adoption.set_defaults(handler=_run_adoption)


def _add_paths(parser: argparse.ArgumentParser, *, with_queries: bool = True) -> None:
    parser.add_argument(
        "paths", nargs="+", type=Path, metavar="PATH", help="스냅샷 폴더, URL 폴더, 또는 수집 루트"
    )
    if with_queries:
        parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES_DIR, help="질의 폴더")
    parser.add_argument("--arenas", type=Path, default=DEFAULT_ARENAS_DIR, help="검색 결과 폴더")


def _run_queries(args: argparse.Namespace) -> int:
    llm = make_llm(args.backend)
    if llm is None:
        print("ANTHROPIC_API_KEY가 없습니다. --backend max로 Claude Code 로그인을 쓰세요.")
        return EXIT_USAGE
    config = CompeteConfig(query_model=args.model, queries_per_page=args.count)
    return asyncio.run(_queries_pages(args, config, llm))


async def _queries_pages(args: argparse.Namespace, config: CompeteConfig, llm: LlmClient) -> int:
    directories = snapshot_dirs(args.paths)
    usages: list[LlmUsage | None] = []
    failed = 0
    for index, directory in enumerate(directories, start=1):
        print(f"\n[{index}/{len(directories)}] {directory}")
        try:
            snapshot = load_snapshot(directory)
            target = truth_path(args.queries, snapshot.url)
            if target.exists() and not args.overwrite:
                print(f"  건너뜀     : 질의가 이미 있습니다 ({target}). --overwrite로 다시 생성")
                continue
            truth = find_truth(snapshot, args.truth)
            if truth is None:
                raise ValueError(f"정답이 없습니다 ({args.truth}). truth 명령을 먼저 실행하세요.")
            query_set = await generate_queries(truth, llm, config)
            save_model(target.parent, target.name, query_set)
        except _PAGE_ERRORS as exc:
            failed += 1
            usages.append(exc.usage if isinstance(exc, LlmError) else None)
            print(f"  실패       : {exc}")
            continue
        usages.append(query_set.usage)
        for line in describe_queries(query_set):
            print(f"  {line}")
        print(f"  저장 위치  : {target}")
    return finish(len(directories), failed, usages)


def _run_export(args: argparse.Namespace) -> int:
    try:
        order = read_urls_file(args.urls_file) if args.urls_file else None
        summary = export_queries(args.queries, args.out, page_order=order)
    except (OSError, ValueError, ValidationError) as exc:
        print(f"오류: {exc}")
        return EXIT_USAGE
    print(f"질의 검수 시트: {args.out} ({summary.rows}행)")
    for url in summary.missing:
        print(f"  질의 없음: {url}")
    return EXIT_OK


def _run_import(args: argparse.Namespace) -> int:
    try:
        summary = import_queries(args.sheet, args.queries)
    except (OSError, ValueError, ValidationError) as exc:
        print(f"오류: {exc}")
        return EXIT_USAGE
    print(
        f"반영: 확인 {summary.confirmed}개, 수정 {summary.replaced}개, "
        f"제외 {summary.dropped}개 → {args.queries}"
    )
    for warning in summary.warnings:
        print(f"  주의: {warning}")
    return EXIT_OK


def _run_arena(args: argparse.Namespace) -> int:
    api_key = os.environ.get(SERPAPI_KEY_ENV)
    if not api_key:
        print(f"{SERPAPI_KEY_ENV}가 없습니다. agent-adoption/.env에 설정하세요.")
        return EXIT_USAGE
    config = CompeteConfig(results=args.results)
    return asyncio.run(_arena_pages(args, config, SerpApiSearch(api_key)))


async def _arena_pages(
    args: argparse.Namespace, config: CompeteConfig, search: SerpApiSearch
) -> int:
    directories = snapshot_dirs(args.paths)
    failed = 0
    for index, directory in enumerate(directories, start=1):
        print(f"\n[{index}/{len(directories)}] {directory}")
        try:
            snapshot = load_snapshot(directory)
            query_set = find_queries(snapshot.url, args.queries)
            if query_set is None or not query_set.queries:
                raise ValueError(
                    f"질의가 없습니다 ({args.queries}). queries 명령을 먼저 실행하세요."
                )
            for query in query_set.queries:
                await _one_arena(snapshot.url, query, args, config, search)
        except _PAGE_ERRORS as exc:
            failed += 1
            print(f"  실패       : {exc}")
    return finish(len(directories), failed, [])


async def _one_arena(
    url: str,
    query: SearchQuery,
    args: argparse.Namespace,
    config: CompeteConfig,
    search: SerpApiSearch,
) -> None:
    try:
        saved, arena = await build_arena(
            url, query, args.arenas, search=search, config=config, overwrite=args.overwrite
        )
    except ArenaExistsError as exc:
        print(f"  건너뜀     : {exc} (--overwrite로 다시 검색)")
        return
    for line in describe_arena(arena):
        print(f"  {line}")
    print(f"  저장 위치  : {saved}")


def _run_adoption(args: argparse.Namespace) -> int:
    llm = make_llm(args.backend)
    if llm is None:
        print("ANTHROPIC_API_KEY가 없습니다. --backend max로 Claude Code 로그인을 쓰세요.")
        return EXIT_USAGE
    config = replace(
        CompeteConfig(), agent_model=args.model, trials=args.trials, max_fetches=args.max_fetches
    )
    return asyncio.run(_adoption_pages(args, config, llm))


async def _adoption_pages(args: argparse.Namespace, config: CompeteConfig, llm: LlmClient) -> int:
    directories = snapshot_dirs(args.paths)
    usages: list[LlmUsage | None] = []
    failed = 0
    for index, directory in enumerate(directories, start=1):
        print(f"\n[{index}/{len(directories)}] {directory}")
        try:
            reports = await adoption_for_snapshot(
                directory, args.arenas, llm, config, queries_dir=args.queries
            )
            saved = save_model(directory, ADOPTION_FILE, MeasurementSet(adoption=reports))
        except _PAGE_ERRORS as exc:
            failed += 1
            print(f"  실패       : {exc}")
            continue
        for report in reports:
            usages.append(report.usage)
            for line in describe_adoption(report):
                print(f"  {line}")
        print(f"  저장 위치  : {saved}")
    return finish(len(directories), failed, usages)


async def adoption_for_snapshot(
    directory: Path,
    arenas_root: Path,
    llm: LlmClient,
    config: CompeteConfig,
    *,
    queries_dir: Path = DEFAULT_QUERIES_DIR,
) -> tuple[AdoptionReport, ...]:
    """Adoption over the frozen arenas of the page's current queries; ValueError if none."""
    snapshot = load_snapshot(directory)
    arenas = current_arenas(arenas_root, snapshot.url, queries_dir)
    if not arenas:
        raise ValueError(
            f"고정된 검색 결과가 없습니다 ({arenas_root}). arena 명령을 먼저 실행하세요."
        )
    target = target_listing(directory, snapshot, config.snippet_chars)
    reports = []
    for arena_directory, arena in arenas:
        competitors = competitor_listings(arena_directory, arena)
        reports.append(await measure_adoption(arena.query, competitors, target, llm, config))
    return tuple(reports)
