"""Main experiment results as a CSV that can be committed.

Usage (from agent-adoption/):
  uv run python scripts/export_main_results.py

Reads each evaluation page's comparison.json (data/eval, kept only in the
private repo: it sits next to the collected pages) and writes only the numbers to
eval/main_results.csv: one row per page with accuracy and adoption before and
after the improved copy, the paired counts behind McNemar's test, the p-values,
the fixes applied and the cost. No page content is copied.
A page without comparison.json is reported and left out.
"""

import csv
import json
import sys
from pathlib import Path
from typing import Any

from agent_adoption.urls import snapshot_key

EVAL_SET = Path("eval/eval_set.csv")
DATA = Path("data/eval")
OUT = Path("eval/main_results.csv")

COLUMNS = (
    "번호",
    "쇼핑몰",
    "URL",
    "스냅샷",
    "적용한 수정",
    "사실 불변 검사",
    "받는 글자 전",
    "받는 글자 후",
    "인지 정확도 전(%)",
    "인지 정확도 후(%)",
    "정답 수 전",
    "정답 수 후",
    "채점 문항 수",
    "정확도 개선 쌍",
    "정확도 악화 쌍",
    "정확도 p",
    "채택 질의",
    "채택률 전(%)",
    "채택률 후(%)",
    "추천 수 전",
    "추천 수 후",
    "채택 시행",
    "채택 개선 쌍",
    "채택 악화 쌍",
    "채택 p",
    "비용(USD)",
)


def load_pages() -> list[dict[str, str]]:
    with EVAL_SET.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def find_comparison(url: str) -> Path | None:
    """Latest snapshot of this URL that has a finished comparison.json."""
    found = sorted((DATA / snapshot_key(url)).glob("*/comparison.json"))
    return found[-1] if found else None


def percent(rate: float | None) -> str:
    return "" if rate is None else f"{rate * 100:.1f}"


def p_text(value: float | None) -> str:
    return "" if value is None else f"{value:.3g}"


def correct_count(accuracy: dict[str, Any]) -> int:
    return sum(1 for item in accuracy["items"] if item["correct"])


def pooled_rate(selected: int, trials: int) -> float | None:
    return selected / trials if trials else None


def total_cost(comparison: dict[str, Any]) -> float:
    usages = [comparison["improvement"]["usage"]]
    for side in ("before", "after"):
        usages.append(comparison[side]["accuracy"]["usage"])
        usages.extend(result["usage"] for result in comparison[side]["adoption"])
    return sum(usage["cost_usd"] for usage in usages if usage)


def test_fields(comparison: dict[str, Any], metric: str) -> tuple[str, str, str]:
    """Improved pairs, worsened pairs and p-values (joined when there are several queries)."""
    tests = [test for test in comparison["tests"] if test["metric"] == metric]
    improved = sum(test["improved"] for test in tests)
    worsened = sum(test["worsened"] for test in tests)
    p_values = " / ".join(p_text(test["p_value"]) for test in tests)
    return (str(improved), str(worsened), p_values) if tests else ("", "", "")


def row(page: dict[str, str], path: Path) -> dict[str, str]:
    comparison = json.loads(path.read_text(encoding="utf-8"))
    before, after = comparison["before"], comparison["after"]
    improvement = comparison["improvement"]
    adoption_before, adoption_after = before["adoption"], after["adoption"]
    selected_before = sum(result["selected"] for result in adoption_before)
    selected_after = sum(result["selected"] for result in adoption_after)
    trials = sum(result["trials"] for result in adoption_before)
    acc_improved, acc_worsened, acc_p = test_fields(comparison, "accuracy")
    ado_improved, ado_worsened, ado_p = test_fields(comparison, "adoption")
    values = (
        page["번호"],
        page["쇼핑몰"],
        page["URL"],
        path.parent.name,
        ", ".join(fix["fix_type"] for fix in improvement["fixes"]),
        "통과" if improvement["invariance"]["passed"] else "실패",
        str(improvement["webfetch_chars_before"]),
        str(improvement["webfetch_chars_after"]),
        percent(before["accuracy"]["accuracy"]),
        percent(after["accuracy"]["accuracy"]),
        str(correct_count(before["accuracy"])),
        str(correct_count(after["accuracy"])),
        str(len(before["accuracy"]["items"])),
        acc_improved,
        acc_worsened,
        acc_p,
        " / ".join(result["query"] for result in adoption_before),
        percent(pooled_rate(selected_before, trials)),
        percent(pooled_rate(selected_after, trials)),
        str(selected_before),
        str(selected_after),
        str(trials),
        ado_improved,
        ado_worsened,
        ado_p,
        f"{total_cost(comparison):.4f}",
    )
    return dict(zip(COLUMNS, values, strict=True))


def main() -> int:
    rows, missing = [], []
    for page in load_pages():
        path = find_comparison(page["URL"])
        if path is None:
            missing.append(page["쇼핑몰"])
            continue
        rows.append(row(page, path))
    with OUT.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{OUT}: {len(rows)}개 페이지")
    if missing:
        print(f"comparison.json 없음: {', '.join(missing)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
