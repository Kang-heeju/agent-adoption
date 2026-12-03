"""How much does adoption move when nothing changed? No model calls.

Usage (from agent-adoption/):
  uv run python scripts/adoption_repeat.py

The original page of every evaluation page was measured a second time under the
main experiment's conditions (same fixed search results, same trial positions):

  uv run agent-adoption adoption <snapshots> --queries eval/queries --arenas data/arenas --trials 30
  (each result then renamed to adoption.repeat.json, next to comparison.json)

Comparing the two runs of the same page gives the run-to-run noise, the yardstick
for the before/after change. Writes eval/adoption_repeat.csv (numbers only).
"""

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agent_adoption.paired_stats import t_interval
from agent_adoption.stats import mcnemar_exact
from agent_adoption.urls import snapshot_key

REPEAT_FILE = "adoption.repeat.json"
COLUMNS = (
    "번호",
    "쇼핑몰",
    "시행",
    "원본 1차 추천",
    "원본 2차 추천",
    "개선 후 추천",
    "1차→2차 뒤바뀐 쌍 (오름/내림)",
    "1차→2차 p",
)


@dataclass(frozen=True)
class RepeatedPage:
    number: str
    name: str
    trials: int
    first: int
    second: int
    improved: int
    rose: int
    fell: int

    @property
    def noise(self) -> float:
        return (self.second - self.first) / self.trials

    @property
    def change(self) -> float:
        return (self.improved - self.first) / self.trials


def adopted(report: dict[str, Any]) -> list[bool]:
    return [run["adopted"] for run in report["runs"]]


def repeated_page(row: dict[str, str], comparison: Any, repeat: Any) -> RepeatedPage | None:
    """One page's two original runs, matched query by query; None when they do not line up."""
    first_runs, second_runs, improved = [], [], 0
    reports = zip(
        comparison["before"]["adoption"],
        repeat["adoption"],
        comparison["after"]["adoption"],
        strict=True,
    )
    for first, second, after in reports:
        if first["query"] != second["query"] or first["trials"] != second["trials"]:
            return None
        first_runs += adopted(first)
        second_runs += adopted(second)
        improved += after["selected"]
    pairs = list(zip(first_runs, second_runs, strict=True))
    return RepeatedPage(
        number=row["번호"],
        name=row["쇼핑몰"],
        trials=len(pairs),
        first=sum(first_runs),
        second=sum(second_runs),
        improved=improved,
        rose=sum(1 for old, new in pairs if not old and new),
        fell=sum(1 for old, new in pairs if old and not new),
    )


def load(eval_set: Path, data: Path) -> list[RepeatedPage]:
    with eval_set.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    pages = []
    for row in rows:
        found = sorted((data / snapshot_key(row["URL"])).glob(f"*/{REPEAT_FILE}"))
        if not found or not (found[-1].parent / "comparison.json").exists():
            continue
        comparison = json.loads((found[-1].parent / "comparison.json").read_text(encoding="utf-8"))
        repeat = json.loads(found[-1].read_text(encoding="utf-8"))
        page = repeated_page(row, comparison, repeat)
        if page is not None and page.trials:
            pages.append(page)
    return pages


def points(rate: float) -> str:
    return f"{rate * 100:+.1f}%p"


def summary(label: str, diffs: list[float]) -> str:
    center, low, high = t_interval(diffs)
    return (
        f"- {label}: 페이지 평균 {points(center)} (95% t 구간 {points(low)} – {points(high)}),"  # noqa: RUF001
        f" 페이지별 범위 {points(min(diffs))} – {points(max(diffs))}"  # noqa: RUF001
    )


def report(pages: list[RepeatedPage], excluded: list[str]) -> list[dict[str, str]]:
    kept = [page for page in pages if page.number not in excluded]
    trials = sum(page.trials for page in kept)
    print(f"## 원본을 같은 조건으로 두 번 잰 채택률 (페이지 {len(kept)}개, 시행 {trials}회씩)")
    print(
        f"- 추천 수: 원본 1차 {sum(page.first for page in kept)},"
        f" 원본 2차 {sum(page.second for page in kept)},"
        f" 개선 후 {sum(page.improved for page in kept)} (모두 {trials}회 중)"
    )
    print(summary("같은 원본의 1차 → 2차 (시행 간 변동)", [page.noise for page in kept]))
    print(summary("원본 1차 → 개선 후 (본실험)", [page.change for page in kept]))
    moved = [page for page in kept if page.first != page.second]
    cells = ", ".join(f"{page.name} {page.first} → {page.second}" for page in moved)
    print(f"- 1차와 2차의 추천 수가 다른 페이지 {len(moved)}개: {cells}")
    rows = []
    for page in pages:
        values = (
            page.number,
            page.name,
            str(page.trials),
            str(page.first),
            str(page.second),
            str(page.improved),
            f"{page.rose}/{page.fell}",
            f"{mcnemar_exact(page.rose, page.fell):.3g}",
        )
        rows.append(dict(zip(COLUMNS, values, strict=True)))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--eval-set", type=Path, default=Path("eval/eval_set.csv"))
    parser.add_argument("--data", type=Path, default=Path("data/eval"))
    parser.add_argument("--out", default="eval/adoption_repeat.csv", help="빈 값이면 쓰지 않음")
    parser.add_argument("--exclude", nargs="*", default=["8"], help="요약에서 뺄 번호")
    args = parser.parse_args()
    pages = load(args.eval_set, args.data)
    if len(pages) < 2:
        print(f"{REPEAT_FILE}이 있는 페이지가 둘 이상 필요합니다: {args.data}", file=sys.stderr)
        return 1
    rows = report(pages, args.exclude)
    if args.out:
        with Path(args.out).open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        print(f"\n{args.out}: {len(rows)}개 페이지")
    return 0


if __name__ == "__main__":
    sys.exit(main())
