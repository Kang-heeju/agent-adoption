"""`export-review` / `import-review`: the 정답 검수 sheet round trip."""

import argparse
from pathlib import Path

from agent_adoption.review_sheet import export_review, import_review
from agent_adoption.store import DEFAULT_TRUTH_DIR
from agent_adoption.url_files import read_urls_file

EXIT_OK = 0
EXIT_USAGE = 2


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    export = commands.add_parser("export-review", help="정답 검수 시트용 CSV를 만듭니다.")
    export.add_argument("--truth", type=Path, default=DEFAULT_TRUTH_DIR, help="정답 폴더")
    export.add_argument("--out", type=Path, required=True, help="CSV 저장 경로")
    export.add_argument(
        "--urls-file", type=Path, help="페이지 번호와 순서를 정할 URL 목록 (평가셋 시트 CSV 등)"
    )
    export.set_defaults(handler=_run_export)

    imported = commands.add_parser("import-review", help="검수한 시트 CSV를 정답에 반영합니다.")
    imported.add_argument("sheet", type=Path, help="검수 결과 CSV")
    imported.add_argument("--truth", type=Path, default=DEFAULT_TRUTH_DIR, help="정답 폴더")
    imported.set_defaults(handler=_run_import)


def _run_export(args: argparse.Namespace) -> int:
    try:
        order = read_urls_file(args.urls_file) if args.urls_file else None
        summary = export_review(args.truth, args.out, page_order=order)
    except (OSError, ValueError) as exc:
        print(f"오류: {exc}")
        return EXIT_USAGE
    print(f"검수 시트: {args.out} ({summary.rows}행)")
    for url in summary.missing:
        print(f"  정답 없음: {url}")
    return EXIT_OK


def _run_import(args: argparse.Namespace) -> int:
    try:
        summary = import_review(args.sheet, args.truth)
    except (OSError, ValueError) as exc:
        print(f"오류: {exc}")
        return EXIT_USAGE
    print(
        f"반영: 확인 {summary.confirmed}개, 수정 {summary.corrected}개, "
        f"제외 {summary.dropped}개 → {args.truth}"
    )
    for warning in summary.warnings:
        print(f"  주의: {warning}")
    return EXIT_OK
