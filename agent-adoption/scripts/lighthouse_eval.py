"""Lighthouse comparison: the evaluation set through Google's checklist tool.

Usage (from agent-adoption/, in a normal terminal: see "Browser" below):
  uv run python scripts/lighthouse_eval.py               # 3 runs per page (missing runs only)
  uv run python scripts/lighthouse_eval.py --runs 5      # more runs
  uv run python scripts/lighthouse_eval.py --skip-run    # summarize saved reports only

Needs Node (npx). Desktop preset like our renderer (1280 px), Korean titles.
Scores move between runs (layout shift, slow loads), so each page runs several
times and the summary reports the run with the median Agentic Browsing score,
plus the range. Full reports hold page content, so they stay in data/lighthouse
(never commit); the summary goes to eval/lighthouse.csv in the shared sheet's
columns, with our baseline accuracy next to it. A failed run is reported and
the rest go on.

Browser: the installed Chrome (auto-updated, 150+ for Agentic Browsing), since
these are third-party pages. Inside a sandboxed shell (Claude Code) that Chrome
exits at once; LIGHTHOUSE_CHROME=<path> picks another build.
"""

import argparse
import csv
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agent_adoption.urls import snapshot_key

LIGHTHOUSE = "lighthouse@13.6.0"
CATEGORIES = ("agentic-browsing", "accessibility", "seo")
PASS_SCORE = 0.9  # Lighthouse's own "passed" line (report-utils showAsPassed)
TIMEOUT_S = 300
MAX_WARNINGS = 5
RANGE_DASH = "\N{EN DASH}"  # docs write ranges with an en dash, not ~ (strikethrough on GitHub)
CHROME_ENV = "LIGHTHOUSE_CHROME"
SYSTEM_CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

EVAL_SET = Path("eval/eval_set.csv")
PAGE_NUMBERS = Path("eval/query_sheet.csv")  # page numbers the shared sheets use
BASELINE = Path("eval/baseline.csv")
REPORTS = Path("data/lighthouse")
SUMMARY = Path("eval/lighthouse.csv")

COLUMNS = (
    "페이지 번호",
    "쇼핑몰",
    "URL",
    "Agentic Browsing 통과(통과/전체)",
    "접근성 점수",
    "SEO 점수",
    "주요 경고",
    "비고",
    "Agentic Browsing 점수",
    "Agentic Browsing 점수 범위",
    "실행 횟수",
    "해당 없음 항목",
    "인지 정확도 기준선(%)",
    "Chrome 주 버전",
)


@dataclass(frozen=True)
class Page:
    number: str
    mall: str
    url: str

    @property
    def folder(self) -> Path:
        return REPORTS / snapshot_key(self.url)

    def run_path(self, run: int) -> Path:
        return self.folder / f"run-{run}.json"

    def saved_runs(self) -> list[dict[str, Any]]:
        files = sorted(self.folder.glob("run-*.json"))
        return [json.loads(file.read_text(encoding="utf-8")) for file in files]


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def load_pages() -> list[Page]:
    numbers = {row["URL"]: row["페이지 번호"] for row in read_rows(PAGE_NUMBERS)}
    return [
        Page(numbers.get(row["URL"], ""), row["쇼핑몰"], row["URL"]) for row in read_rows(EVAL_SET)
    ]


def run_lighthouse(page: Page, run: int, chrome: str) -> str | None:
    """Run one page once; returns an error message, or None when the report was saved."""
    output = page.run_path(run)
    command = [
        "npx",
        "--yes",
        LIGHTHOUSE,
        page.url,
        "--preset=desktop",
        f"--only-categories={','.join(CATEGORIES)}",
        "--locale=ko",
        "--output=json",
        f"--output-path={output}",
        "--chrome-flags=--headless=new",
        "--quiet",
    ]
    env = {**os.environ, "CHROME_PATH": chrome}
    try:
        done = subprocess.run(command, env=env, capture_output=True, text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return f"{TIMEOUT_S}초 안에 끝나지 않음"
    if done.returncode != 0 or not output.exists():
        output.unlink(missing_ok=True)
        last = (done.stderr.strip().splitlines() or ["알 수 없는 오류"])[0]
        return f"Lighthouse 실패: {last[:200]}"
    return None


def summarize(page: Page, errors: list[str], baseline: dict[str, str]) -> dict[str, str]:
    row = dict.fromkeys(COLUMNS, "")
    row.update({"페이지 번호": page.number, "쇼핑몰": page.mall, "URL": page.url})
    row["인지 정확도 기준선(%)"] = baseline.get(page.url, "")
    reports = page.saved_runs()
    if not reports:
        row["비고"] = "; ".join(errors) or "보고서 없음"
        return row
    scores = [agentic_score(report) for report in reports]
    report = median_run(reports)
    categories, audits = report["categories"], report["audits"]
    passed, total, skipped = agentic_fraction(categories["agentic-browsing"], audits)
    row["Agentic Browsing 통과(통과/전체)"] = f"{passed}/{total}"
    row["Agentic Browsing 점수"] = percent(agentic_score(report))
    row["Agentic Browsing 점수 범위"] = f"{percent(min(scores))}{RANGE_DASH}{percent(max(scores))}"
    row["실행 횟수"] = str(len(reports))
    row["해당 없음 항목"] = ", ".join(skipped)
    row["접근성 점수"] = percent(categories["accessibility"]["score"])
    row["SEO 점수"] = percent(categories["seo"]["score"])
    row["주요 경고"] = "; ".join(failed_audits(categories, audits)[:MAX_WARNINGS])
    row["비고"] = "; ".join(errors + notes(report))
    row["Chrome 주 버전"] = chrome_major(report)
    return row


def agentic_score(report: dict[str, Any]) -> float:
    score = report["categories"]["agentic-browsing"]["score"]
    return float(score) if score is not None else 0.0


def median_run(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """The run with the median Agentic Browsing score (the lower middle one for an even count)."""
    ordered = sorted(reports, key=agentic_score)
    return ordered[(len(ordered) - 1) // 2]


def agentic_fraction(
    category: dict[str, Any], audits: dict[str, Any]
) -> tuple[int, int, list[str]]:
    """Passed / counted audits, counted the way the Lighthouse report does."""
    passed, total, skipped = 0, 0, []
    for ref in category["auditRefs"]:
        audit = audits[ref["id"]]
        mode = audit["scoreDisplayMode"]
        if mode in ("notApplicable", "manual"):
            skipped.append(ref["id"])
        elif mode != "informative":
            total += 1
            passed += audit["score"] is not None and audit["score"] >= PASS_SCORE
    return passed, total, skipped


def failed_audits(categories: dict[str, Any], audits: dict[str, Any]) -> list[str]:
    """Failed audit titles, once each: Agentic Browsing first, then the heaviest."""
    ranks: dict[str, tuple[bool, float]] = {}
    for category in categories.values():
        agentic = category["id"] == "agentic-browsing"
        for ref in category["auditRefs"]:
            audit = audits[ref["id"]]
            score, mode = audit["score"], audit["scoreDisplayMode"]
            failed = mode == "error" or (score is not None and score < PASS_SCORE)
            if failed and (ref["weight"] > 0 or agentic):
                rank = (not agentic, -ref["weight"])
                ranks[audit["title"]] = min(ranks.get(audit["title"], rank), rank)
    return sorted(ranks, key=lambda title: ranks[title])


def notes(report: dict[str, Any]) -> list[str]:
    found = []
    if report.get("runtimeError"):
        found.append(f"실행 오류: {report['runtimeError'].get('code')}")
    found.extend(str(warning)[:120] for warning in report.get("runWarnings", []))
    final = report.get("finalDisplayedUrl")
    if final and final != report.get("requestedUrl"):
        found.append(f"최종 URL: {final}")
    return found


def chrome_major(report: dict[str, Any]) -> str:
    """Only the major version: Chrome's reduced user agent hides the rest (156.0.0.0)."""
    match = re.search(r"Chrome/(\d+)", report.get("environment", {}).get("hostUserAgent", ""))
    return match.group(1) if match else ""


def percent(score: float | None) -> str:
    return "" if score is None else str(round(score * 100))


def load_baseline() -> dict[str, str]:
    return {row["URL"]: row["인지 정확도(%)"] for row in read_rows(BASELINE)}


def chrome_path() -> str:
    chosen = os.environ.get(CHROME_ENV) or str(SYSTEM_CHROME)
    if not Path(chosen).exists():
        raise SystemExit(f"Chrome이 없습니다: {chosen} ({CHROME_ENV}로 경로를 지정하세요)")
    return chosen


def run_missing(pages: list[Page], runs: int, chrome: str) -> dict[str, list[str]]:
    errors: dict[str, list[str]] = {page.url: [] for page in pages}
    for run in range(1, runs + 1):
        for index, page in enumerate(pages, start=1):
            if page.run_path(run).exists():
                continue
            page.folder.mkdir(parents=True, exist_ok=True)
            print(f"[{run}회차 {index}/{len(pages)}] {page.mall}", flush=True)
            error = run_lighthouse(page, run, chrome)
            if error:
                errors[page.url].append(f"{run}회차 {error}")
            print(f"  {error or '완료'}", flush=True)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=3, help="페이지당 실행 횟수 (기본 3)")
    parser.add_argument("--skip-run", action="store_true", help="저장된 보고서만 요약")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs는 1 이상이어야 합니다")

    pages = load_pages()
    errors = {} if args.skip_run else run_missing(pages, args.runs, chrome_path())
    baseline = load_baseline()
    rows = [summarize(page, errors.get(page.url, []), baseline) for page in pages]
    with SUMMARY.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    missing = [row["쇼핑몰"] for row in rows if not row["Agentic Browsing 통과(통과/전체)"]]
    print(f"\n요약: {SUMMARY} ({len(rows) - len(missing)}/{len(rows)}개)")
    if missing:
        print(f"보고서 없음: {', '.join(missing)} (다시 실행하면 남은 실행만 처리)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
