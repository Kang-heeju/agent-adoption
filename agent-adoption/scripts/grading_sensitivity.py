"""How much of the accuracy gain could be the answer key's wording? No model calls.

Usage (from agent-adoption/):
  uv run python scripts/grading_sensitivity.py

The improved copy states each value in the answer key's own wording, and grading
compares answers with that wording. So a gain can mean "the agent now receives the
value" or only "the agent now phrases it like the key". The trial records tell the
two apart: a wrong answer is either no answer (the agent did not find the value)
or an answer in other words.

- strict accuracy: as graded in the main experiment
- lenient upper bound: every non-empty answer counted as right
- improved pairs split by what the "before" answer was (none, or other words)

Writes eval/answered_but_wrong.csv: each distinct answer that was graded wrong
although the agent did answer, with how often it occurred, for a human to judge.
"""

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from agent_adoption.urls import snapshot_key

COLUMNS = ("번호", "쇼핑몰", "항목", "질문", "정답", "에이전트 답", "수정 전 횟수", "수정 후 횟수")
SIDES = ("before", "after")


def answered(item: dict[str, Any]) -> bool:
    text = (item["answered"] or "").strip()
    return bool(text) and text.lower() != "null"


def paired_items(comparison: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    after = {
        (item["fact_key"], item["trial"]): item for item in comparison["after"]["accuracy"]["items"]
    }
    return [
        (item, after[(item["fact_key"], item["trial"])])
        for item in comparison["before"]["accuracy"]["items"]
    ]


def load(eval_set: Path, data: Path, file_name: str) -> list[tuple[dict[str, str], Any]]:
    with eval_set.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    loaded = []
    for row in rows:
        found = sorted((data / snapshot_key(row["URL"])).glob(f"*/{file_name}"))
        if found:
            loaded.append((row, json.loads(found[-1].read_text(encoding="utf-8"))))
    return loaded


def tally(pages: list[tuple[dict[str, str], Any]]) -> tuple[Counter[str], dict[Any, Counter[str]]]:
    counts: Counter[str] = Counter()
    wrong_answers: dict[Any, Counter[str]] = {}
    for row, comparison in pages:
        for before, after in paired_items(comparison):
            counts["pairs"] += 1
            for side, item in zip(SIDES, (before, after), strict=True):
                counts[f"{side} correct"] += item["correct"]
                if not item["correct"] and answered(item):
                    counts[f"{side} answered wrong"] += 1
                    key = (
                        row["번호"],
                        row["쇼핑몰"],
                        item["fact_key"],
                        item["question"],
                        item["expected"],
                        item["answered"].strip(),
                    )
                    wrong_answers.setdefault(key, Counter())[side] += 1
            if not before["correct"] and after["correct"]:
                kind = "answered" if answered(before) else "empty"
                counts[f"improved, before {kind}"] += 1
                counts[f"improved, cause {before['cause']}"] += 1
            if before["correct"] and not after["correct"]:
                counts[f"worsened, after {'answered' if answered(after) else 'empty'}"] += 1
    return counts, wrong_answers


def rate(count: int, total: int) -> str:
    return f"{count:,}/{total:,} ({count / total * 100:.1f}%)"


def report(counts: Counter[str]) -> None:
    pairs = counts["pairs"]
    improved = counts["improved, before empty"] + counts["improved, before answered"]
    worsened = counts["worsened, after empty"] + counts["worsened, after answered"]
    print("## 채점 기준에 따른 인지 정확도")
    for label, extra in (("엄격 (본실험 채점)", 0), ("너그러운 상한 (답을 했으면 정답)", 1)):
        values = [
            rate(counts[f"{side} correct"] + extra * counts[f"{side} answered wrong"], pairs)
            for side in SIDES
        ]
        print(f"- {label}: {values[0]} → {values[1]}")
    print("\n## 개선 쌍(수정 전 오답 → 수정 후 정답)의 수정 전 답")
    print(f"- 답하지 못함: {rate(counts['improved, before empty'], improved)}")
    print(f"- 다른 표기로 답함: {rate(counts['improved, before answered'], improved)}")
    causes = sorted(
        (
            (key.removeprefix("improved, cause "), value)
            for key, value in counts.items()
            if key.startswith("improved, cause ")
        ),
        key=lambda pair: -pair[1],
    )
    print("- 수정 전 진단: " + ", ".join(f"{cause} {count:,}" for cause, count in causes))
    print(f"\n## 악화 쌍 {worsened}개")
    print(f"- 수정 후 답하지 못함 {counts['worsened, after empty']}")
    print(f"- 수정 후 다른 표기로 답함 {counts['worsened, after answered']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--eval-set", type=Path, default=Path("eval/eval_set.csv"))
    parser.add_argument("--data", type=Path, default=Path("data/eval"))
    parser.add_argument("--file", default="comparison.json")
    parser.add_argument("--out", default="eval/answered_but_wrong.csv", help="빈 값이면 쓰지 않음")
    args = parser.parse_args()
    pages = load(args.eval_set, args.data, args.file)
    if not pages:
        print(f"{args.file}이 있는 페이지가 없습니다: {args.data}", file=sys.stderr)
        return 1
    counts, wrong_answers = tally(pages)
    report(counts)
    if args.out:
        with Path(args.out).open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(COLUMNS)
            for key, sides in sorted(
                wrong_answers.items(), key=lambda pair: (int(pair[0][0]), pair[0])
            ):
                writer.writerow([*key, sides["before"], sides["after"]])
        print(f"\n{args.out}: 서로 다른 답 {len(wrong_answers)}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
