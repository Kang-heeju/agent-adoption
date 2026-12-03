"""Re-analysis of the main experiment with the page as the unit. No model calls.

Usage (from agent-adoption/):
  uv run python scripts/reanalyze_stats.py                       # main experiment
  uv run python scripts/reanalyze_stats.py --file comparison.mid.json --out ""   # another model

The main report tests each page with McNemar over (fact, trial) pairs. Trials of
one question are not independent, and nineteen pages are tested without a
multiple-comparison correction. This script reads the same comparison.json files
and reports what survives when those two points are handled:

- per page: a sign-flip permutation test over facts (one difference per fact),
  and Holm-adjusted p-values for it and for the reported McNemar values
- overall: the mean per-page change with a page-resampled bootstrap interval,
  and an exact Wilcoxon signed-rank test over pages
- how repeatable trials are (share of fact x side cells that are all right or all wrong)

Writes eval/stats_reanalysis.csv (numbers only, no page content) and prints tables.
"""

import argparse
import csv
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agent_adoption.paired_stats import (
    binary_icc,
    cluster_bootstrap_interval,
    holm_adjust,
    sign_flip_p,
    t_critical_95,
    t_interval,
    wilcoxon_signed_rank_p,
)
from agent_adoption.urls import snapshot_key

ALPHA = 0.05
COLUMNS = (
    "번호",
    "쇼핑몰",
    "정답 항목 수",
    "인지 정확도 전(%)",
    "인지 정확도 후(%)",
    "오른 항목",
    "내린 항목",
    "McNemar p",
    "McNemar p (Holm)",
    "항목 단위 p",
    "항목 단위 p (Holm)",
    "채택률 전(%)",
    "채택률 후(%)",
    "채택 McNemar p",
    "채택 McNemar p (Holm)",
)


@dataclass(frozen=True)
class FactCell:
    before: int
    after: int
    trials: int

    @property
    def diff(self) -> float:
        return (self.after - self.before) / self.trials


@dataclass(frozen=True)
class Page:
    number: str
    name: str
    facts: tuple[FactCell, ...]
    accuracy_p: float
    adopted_before: int
    adopted_after: int
    adoption_trials: int
    adoption_p: float | None
    runs: tuple[tuple[int, bool, bool], ...] = ()  # (our position, adopted before, adopted after)

    @property
    def accuracy_before(self) -> float:
        return sum(fact.before for fact in self.facts) / sum(fact.trials for fact in self.facts)

    @property
    def accuracy_after(self) -> float:
        return sum(fact.after for fact in self.facts) / sum(fact.trials for fact in self.facts)

    @property
    def accuracy_diff(self) -> float:
        return self.accuracy_after - self.accuracy_before

    @property
    def fact_p(self) -> float:
        return sign_flip_p([fact.diff for fact in self.facts])

    @property
    def adoption_diff(self) -> float:
        return (self.adopted_after - self.adopted_before) / self.adoption_trials


def fact_cells(before: dict[str, Any], after: dict[str, Any]) -> tuple[FactCell, ...]:
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for item in before["items"]:
        counts[item["fact_key"]][0] += item["correct"]
        counts[item["fact_key"]][2] += 1
    for item in after["items"]:
        counts[item["fact_key"]][1] += item["correct"]
    return tuple(FactCell(b, a, n) for b, a, n in counts.values())


def test_p(comparison: dict[str, Any], metric: str) -> float | None:
    values = [test["p_value"] for test in comparison["tests"] if test["metric"] == metric]
    return min(values) if values else None


def load_page(row: dict[str, str], path: Path) -> Page:
    comparison = json.loads(path.read_text(encoding="utf-8"))
    before, after = comparison["before"], comparison["after"]
    accuracy_p = test_p(comparison, "accuracy")
    return Page(
        number=row["번호"],
        name=row["쇼핑몰"],
        facts=fact_cells(before["accuracy"], after["accuracy"]),
        accuracy_p=1.0 if accuracy_p is None else accuracy_p,
        adopted_before=sum(result["selected"] for result in before["adoption"]),
        adopted_after=sum(result["selected"] for result in after["adoption"]),
        adoption_trials=sum(result["trials"] for result in before["adoption"]),
        adoption_p=test_p(comparison, "adoption"),
        runs=tuple(
            (run["target_position"], run["adopted"], paired["adopted"])
            for old, new in zip(before["adoption"], after["adoption"], strict=True)
            for run, paired in zip(old["runs"], new["runs"], strict=True)
        ),
    )


def load_pages(eval_set: Path, data: Path, file_name: str) -> list[Page]:
    with eval_set.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    pages = []
    for row in rows:
        found = sorted((data / snapshot_key(row["URL"])).glob(f"*/{file_name}"))
        if found:
            pages.append(load_page(row, found[-1]))
    return pages


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def fact_mean_diff(pages: list[Page]) -> float:
    """Mean change over facts, each fact counting once whatever its number of trials."""
    return mean([fact.diff for page in pages for fact in page.facts])


def percent(rate: float) -> str:
    return f"{rate * 100:.1f}"


def points(rate: float) -> str:
    return f"{rate * 100:+.1f}%p"


def p_text(value: float | None) -> str:
    return "" if value is None else f"{value:.3g}"


def interval_text(pages: list[Page], statistic: Any) -> str:
    low, high = cluster_bootstrap_interval(pages, statistic, seed=20261203)
    return f"{points(statistic(pages))} (95% 구간 {points(low)} – {points(high)})"  # noqa: RUF001


def t_text(diffs: list[float]) -> str:
    """Mean change with its t interval and the smallest change this many pages could detect."""
    center, low, high = t_interval(diffs)
    spread = (high - low) / 2 / t_critical_95(len(diffs) - 1)  # standard error
    detectable = (t_critical_95(len(diffs) - 1) + 0.862) * spread  # 80% power
    return (
        f"{points(center)} (95% t 구간 {points(low)} – {points(high)},"  # noqa: RUF001
        f" 검정력 80%로 잡을 수 있는 최소 변화 {detectable * 100:.1f}%p)"
    )


def icc_text(facts: list["FactCell"]) -> str:
    """ICC by side, for each number of trials in use (pages can differ in trials)."""
    parts = []
    for trials in sorted({fact.trials for fact in facts}):
        group = [fact for fact in facts if fact.trials == trials]
        for label, counts in (
            ("수정 전", [fact.before for fact in group]),
            ("수정 후", [fact.after for fact in group]),
        ):
            icc = binary_icc(counts, trials)
            if icc is not None:
                worth = 1 / (1 + (trials - 1) * icc)
                parts.append(
                    f"{trials}회 시행 {label} ICC {icc:.2f}(시행 1회가 독립 시행 {worth:.2f}회 몫)"
                )
    return ", ".join(parts)


def page_rows(pages: list[Page]) -> list[dict[str, str]]:
    mcnemar = holm_adjust([page.accuracy_p for page in pages])
    by_fact = holm_adjust([page.fact_p for page in pages])
    measured = [page for page in pages if page.adoption_p is not None]
    adoption = dict(
        zip(
            (page.number for page in measured),
            holm_adjust([page.adoption_p or 1.0 for page in measured]),
            strict=True,
        )
    )
    rows = []
    for page, holm_m, holm_f in zip(pages, mcnemar, by_fact, strict=True):
        values = (
            page.number,
            page.name,
            str(len(page.facts)),
            percent(page.accuracy_before),
            percent(page.accuracy_after),
            str(sum(1 for fact in page.facts if fact.diff > 0)),
            str(sum(1 for fact in page.facts if fact.diff < 0)),
            p_text(page.accuracy_p),
            p_text(holm_m),
            p_text(page.fact_p),
            p_text(holm_f),
            percent(page.adopted_before / page.adoption_trials) if page.adoption_trials else "",
            percent(page.adopted_after / page.adoption_trials) if page.adoption_trials else "",
            p_text(page.adoption_p),
            p_text(adoption.get(page.number)),
        )
        rows.append(dict(zip(COLUMNS, values, strict=True)))
    return rows


def significant(rows: list[dict[str, str]], column: str) -> int:
    return sum(1 for row in rows if row[column] and float(row[column]) < ALPHA)


def print_accuracy(pages: list[Page], rows: list[dict[str, str]]) -> None:
    facts = [fact for page in pages for fact in page.facts]
    cells = [count for fact in facts for count in (fact.before, fact.after)]
    unanimous = sum(1 for fact in facts for c in (fact.before, fact.after) if c in (0, fact.trials))
    print("## 인지 정확도")
    trials = "·".join(str(count) for count in sorted({fact.trials for fact in facts}))
    print(f"- 페이지 {len(pages)}개, 정답 항목 {len(facts)}개, 항목당 시행 {trials}회")
    print(f"- 항목 평균 변화: {interval_text(pages, fact_mean_diff)}")
    macro = interval_text(pages, lambda sample: mean([page.accuracy_diff for page in sample]))
    print(f"- 페이지 평균 변화(부트스트랩): {macro}")
    print(f"- 페이지 평균 변화(t 구간): {t_text([page.accuracy_diff for page in pages])}")
    wilcoxon = wilcoxon_signed_rank_p([page.accuracy_diff for page in pages])
    up = sum(1 for page in pages if page.accuracy_diff > 0)
    down = sum(1 for page in pages if page.accuracy_diff < 0)
    print(f"- 페이지 단위 Wilcoxon 부호순위 검정: p={p_text(wilcoxon)} (오름 {up}, 내림 {down})")
    risen = sum(1 for fact in facts if fact.diff > 0)
    fallen = sum(1 for fact in facts if fact.diff < 0)
    print(f"- 항목 단위: 오름 {risen}, 내림 {fallen}, 같음 {len(facts) - risen - fallen}")
    print(
        f"- 시행 반복성: 항목별 전후 {len(cells)}칸 중 {unanimous}칸"
        f"({unanimous / len(cells) * 100:.0f}%)이 전부 맞거나 전부 틀림. {icc_text(facts)}"
    )
    print(
        f"- 유의한 페이지(p<{ALPHA}): McNemar {significant(rows, 'McNemar p')}"
        f" → Holm 보정 {significant(rows, 'McNemar p (Holm)')},"
        f" 항목 단위 검정 {significant(rows, '항목 단위 p')}"
        f" → Holm 보정 {significant(rows, '항목 단위 p (Holm)')}"
    )


def print_adoption(pages: list[Page], label: str) -> None:
    if not pages:
        return
    macro = interval_text(pages, lambda sample: mean([page.adoption_diff for page in sample]))
    wilcoxon = wilcoxon_signed_rank_p([page.adoption_diff for page in pages])
    up = sum(1 for page in pages if page.adoption_diff > 0)
    down = sum(1 for page in pages if page.adoption_diff < 0)
    print(
        f"- {label} {len(pages)}개: 페이지 평균 변화 {macro},"
        f" Wilcoxon p={p_text(wilcoxon)} (오름 {up}, 내림 {down})"
    )
    print(f"  - t 구간: {t_text([page.adoption_diff for page in pages])}")


def spearman(first: list[float], second: list[float]) -> float | None:
    """Spearman rank correlation (mean ranks for ties); None when either side is constant."""

    def ranks(values: list[float]) -> list[float]:
        order = sorted(range(len(values)), key=lambda index: values[index])
        result = [0.0] * len(values)
        start = 0
        while start < len(order):
            end = start
            while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
                end += 1
            for position in range(start, end + 1):
                result[order[position]] = (start + end) / 2 + 1
            start = end + 1
        return result

    a, b = ranks(first), ranks(second)
    mean_a, mean_b = mean(a), mean(b)
    spread = sum((x - mean_a) ** 2 for x in a) * sum((y - mean_b) ** 2 for y in b)
    if spread == 0:
        return None
    return sum((x - mean_a) * (y - mean_b) for x, y in zip(a, b, strict=True)) / spread**0.5


def print_correlation(pages: list[Page]) -> None:
    """Does adoption rise where reading improved? Pages with room to rise only."""
    room = [page for page in pages if page.adopted_before < page.adoption_trials]
    for label, group in (("전체", pages), ("원본 채택률이 100%가 아닌", room)):
        rho = spearman(
            [page.accuracy_diff for page in group], [page.adoption_diff for page in group]
        )
        if rho is not None:
            print(
                f"- 인지 정확도 변화와 채택률 변화의 순위 상관({label} {len(group)}개): {rho:+.2f}"
            )


def print_positions(pages: list[Page]) -> None:
    """Adoption by where our page sat in the search results (it rotates with the trial)."""
    counts: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0])
    for page in pages:
        for position, before, after in page.runs:
            counts[position][0] += 1
            counts[position][1] += before
            counts[position][2] += after
    cells = [
        f"{position}번째 {before / total * 100:.0f}% → {after / total * 100:.0f}% ({total}회)"
        for position, (total, before, after) in sorted(counts.items())
    ]
    if cells:
        print("- 검색 결과에서 우리 페이지의 위치별 채택률: " + ", ".join(cells))


def print_table(rows: list[dict[str, str]]) -> None:
    print("\n| " + " | ".join(COLUMNS) + " |")
    print("|" + "---|" * len(COLUMNS))
    for row in rows:
        print("| " + " | ".join(row[column] for column in COLUMNS) + " |")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--eval-set", type=Path, default=Path("eval/eval_set.csv"))
    parser.add_argument("--data", type=Path, default=Path("data/eval"))
    parser.add_argument("--file", default="comparison.json")
    parser.add_argument("--out", default="eval/stats_reanalysis.csv", help="빈 값이면 쓰지 않음")
    parser.add_argument("--exclude-adoption", nargs="*", default=["8"], help="채택률에서 뺄 번호")
    args = parser.parse_args()
    pages = load_pages(args.eval_set, args.data, args.file)
    if not pages:
        print(f"{args.file}이 있는 페이지가 없습니다: {args.data}", file=sys.stderr)
        return 1
    rows = page_rows(pages)
    print_accuracy(pages, rows)
    measured = [page for page in pages if page.adoption_trials]
    kept = [page for page in measured if page.number not in args.exclude_adoption]
    print("\n## 채택률")
    print_adoption(measured, "전체")
    if len(kept) < len(measured):
        print_adoption(kept, f"{', '.join(args.exclude_adoption)}번 제외")
    print_correlation(kept)
    print_positions(kept)
    print(
        f"- 유의한 페이지(p<{ALPHA}): McNemar {significant(rows, '채택 McNemar p')}"
        f" → Holm 보정 {significant(rows, '채택 McNemar p (Holm)')}"
    )
    print_table(rows)
    if args.out:
        with Path(args.out).open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        print(f"\n{args.out}: {len(rows)}개 페이지")
    return 0


if __name__ == "__main__":
    sys.exit(main())
