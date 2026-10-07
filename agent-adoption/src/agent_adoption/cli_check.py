"""`agent-adoption check`: static check v0 over collected snapshots."""

import argparse
from pathlib import Path

from pydantic import ValidationError

from agent_adoption.check_output import describe_report, summary_row, write_summary_csv
from agent_adoption.checks.report import run_static_check
from agent_adoption.store import (
    DEFAULT_TRUTH_DIR,
    STATIC_CHECK_FILE,
    find_snapshot_dirs,
    find_truth,
    load_snapshot,
    save_model,
)

EXIT_OK = 0
EXIT_SOME_FAILED = 1
EXIT_USAGE = 2


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    check = commands.add_parser(
        "check", help="수집한 스냅샷을 정적 검사합니다 (static_check.json 저장)."
    )
    check.add_argument(
        "paths", nargs="+", type=Path, metavar="PATH", help="스냅샷 폴더, URL 폴더, 또는 수집 루트"
    )
    check.add_argument(
        "--truth",
        type=Path,
        default=DEFAULT_TRUTH_DIR,
        help="정답 파일, 또는 <스냅샷 키>.json 정답 파일들이 있는 폴더",
    )
    check.add_argument("--csv", type=Path, help="페이지별 요약 CSV 저장 경로")
    check.set_defaults(handler=lambda args: run_check(args.paths, args.truth, args.csv))


def run_check(paths: list[Path], truth_source: Path, csv_path: Path | None) -> int:
    directories = [directory for path in paths for directory in find_snapshot_dirs(path)]
    if not directories:
        print("스냅샷을 찾지 못했습니다. collect로 수집한 폴더를 지정하세요.")
        return EXIT_USAGE
    rows, failed = [], 0
    for index, directory in enumerate(directories, start=1):
        print(f"\n[{index}/{len(directories)}] {directory}")
        row = _check_one(directory, truth_source)
        if row is None:
            failed += 1
        else:
            rows.append(row)
    if csv_path is not None:
        write_summary_csv(csv_path, rows)
        print(f"\n요약 CSV: {csv_path}")
    print(f"\n완료: {len(rows)}개 검사, {failed}개 실패")
    return EXIT_SOME_FAILED if failed else EXIT_OK


def _check_one(directory: Path, truth_source: Path) -> dict[str, str] | None:
    try:
        snapshot = load_snapshot(directory)
        truth = find_truth(snapshot, truth_source)
        report = run_static_check(directory, snapshot, truth)
        saved = save_model(directory, STATIC_CHECK_FILE, report)
    except (OSError, ValidationError, ValueError) as exc:
        print(f"  실패       : {exc}")
        return None
    print(f"  URL        : {snapshot.url}")
    for line in describe_report(report):
        print(f"  {line}")
    print(f"  저장 위치  : {saved}")
    return summary_row(snapshot, report)
