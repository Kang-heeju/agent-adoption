"""Tables for the week 7 analysis, from the result files of the main experiment.

Usage (from agent-adoption/):
  uv run python scripts/summarize_experiment.py                  # markdown tables to stdout
  uv run python scripts/summarize_experiment.py --csv eval/model_check.csv
  uv run python scripts/summarize_experiment.py --snapshots data/dev --pages samples/dev_pages.csv

Reads, per page of the evaluation set, the newest snapshot folder under --snapshots:
  comparison.json      low-cost model, before/after (scripts/run_main_experiment.sh)
  comparison.mid.json  mid-tier model on a few pages (scripts/run_week7_checks.sh)
  effects.json         each fix type alone, by accuracy (scripts/run_week7_checks.sh)
Missing files are skipped and counted. Nothing is measured here and no page content is
printed: only counts, rates and p-values, so the CSV can be committed.

Without the result files (data/eval lives only in the private repo) the main table is built from
eval/main_results.csv, the committed numbers written by scripts/export_main_results.py,
for the pages asked for only (matched by URL). That file pools the pairs of a page's
queries, so a page with several tests is marked "?" instead of significant.
That file is never written here: --csv refuses its name.
"""

import argparse
import csv
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from agent_adoption.models import Comparison, EffectsReport, MeasurementSet, PairedTest
from agent_adoption.store import find_snapshot_dirs
from agent_adoption.urls import snapshot_key

ROOT = Path(__file__).resolve().parents[1]
MAIN_FILE, MID_FILE, EFFECTS_FILE = "comparison.json", "comparison.mid.json", "effects.json"
ALPHA = 0.05
EXPORTED = ROOT / "eval" / "main_results.csv"  # written by export_main_results.py only


@dataclass(frozen=True)
class Page:
    number: str
    mall: str
    url: str
    directory: Path | None  # newest snapshot folder, None when the page was never collected


@dataclass(frozen=True)
class Rate:
    hits: int
    total: int

    def __str__(self) -> str:
        return "-" if self.total == 0 else f"{self.hits / self.total:.0%}"

    def plus(self, other: "Rate") -> "Rate":
        return Rate(self.hits + other.hits, self.total + other.total)


def read_pages(pages_csv: Path, snapshots: Path) -> list[Page]:
    with pages_csv.open(encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    pages = []
    for row in rows:
        found = find_snapshot_dirs(snapshots / snapshot_key(row["URL"]))
        mall = row.get("쇼핑몰") or row.get("몰") or ""
        directory = found[0] if found else None
        pages.append(Page(row["번호"], mall.split(" (")[0], row["URL"], directory))
    return pages


def load[T: (Comparison, EffectsReport)](page: Page, name: str, model: type[T]) -> T | None:
    if page.directory is None or not (page.directory / name).is_file():
        return None
    return model.model_validate_json((page.directory / name).read_text(encoding="utf-8"))


def accuracy(measured: MeasurementSet) -> Rate:
    items = measured.accuracy.items if measured.accuracy else ()
    return Rate(sum(item.correct for item in items), len(items))


def adoption(measured: MeasurementSet) -> Rate:
    return Rate(
        sum(r.selected for r in measured.adoption), sum(r.trials for r in measured.adoption)
    )


def p_text(tests: Iterable[PairedTest]) -> str:
    values = [test.p_value for test in tests if test.p_value is not None]
    return ", ".join(f"{value:.2g}" for value in values) or "-"


def flips(tests: Iterable[PairedTest]) -> str:
    """Pairs that went wrong -> right / right -> wrong."""
    found = list(tests)
    return f"{sum(t.improved for t in found)}/{sum(t.worsened for t in found)}"


def significant(tests: Iterable[PairedTest]) -> bool:
    """Any paired test of the metric below ALPHA with more improved than worsened pairs."""
    return any(
        test.p_value is not None and test.p_value < ALPHA and test.improved > test.worsened
        for test in tests
    )


def main_rows(pages: list[Page], name: str) -> list[dict[str, str]]:
    rows = []
    for page in pages:
        comparison = load(page, name, Comparison)
        if comparison is None:
            continue
        acc = [test for test in comparison.tests if test.metric == "accuracy"]
        ado = [test for test in comparison.tests if test.metric == "adoption"]
        before_acc, after_acc = accuracy(comparison.before), accuracy(comparison.after)
        before_ado, after_ado = adoption(comparison.before), adoption(comparison.after)
        rows.append(
            {
                "번호": page.number,
                "쇼핑몰": page.mall,
                "모델": comparison.before.accuracy.model if comparison.before.accuracy else "",
                "정확도 전": f"{before_acc.hits}/{before_acc.total}",
                "정확도 후": f"{after_acc.hits}/{after_acc.total}",
                "인지 정확도": f"{before_acc} → {after_acc}",
                "정확도 p": p_text(acc),
                "정확도 개선/악화 쌍": flips(acc),
                "정확도 유의": "O" if significant(acc) else "",
                "채택 전": f"{before_ado.hits}/{before_ado.total}",
                "채택 후": f"{after_ado.hits}/{after_ado.total}",
                "채택률": f"{before_ado} → {after_ado}",
                "채택 p": p_text(ado),
                "채택 유의": "O" if significant(ado) else "",
            }
        )
    return rows


def _p_values(text: str) -> list[float]:
    return [float(part) for part in text.split("/") if part.strip()]


def csv_significant(p_values: str, improved: str, worsened: str) -> bool | None:
    """Significant improvement by the exported CSV. None: several tests, pairs pooled.

    The CSV keeps one p-value per query but sums the pairs, so with two queries a
    significant worsening of one cannot be told from an improvement of the other.
    """
    values = _p_values(p_values)
    if len(values) > 1:
        return None
    return bool(values) and values[0] < ALPHA and int(improved) > int(worsened)


def _mark(row: dict[str, str], p_column: str, improved: str, worsened: str) -> str:
    found = csv_significant(row[p_column], row[improved], row[worsened])
    return "?" if found is None else ("O" if found else "")


def exported_rows(path: Path, urls: set[str]) -> list[dict[str, str]]:
    """Rows of the committed CSV for these URLs, in the shape `main_rows` returns."""
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as file:
        exported = [row for row in csv.DictReader(file) if row["URL"] in urls]
    rows = []
    for row in exported:
        acc = Rate(int(row["정답 수 전"]), int(row["채점 문항 수"]))
        acc_after = Rate(int(row["정답 수 후"]), int(row["채점 문항 수"]))
        ado = Rate(int(row["추천 수 전"]), int(row["채택 시행"]))
        ado_after = Rate(int(row["추천 수 후"]), int(row["채택 시행"]))
        rows.append(
            {
                "번호": row["번호"],
                "쇼핑몰": row["쇼핑몰"].split(" (")[0],
                "모델": f"{path.name}에서",
                "정확도 전": f"{acc.hits}/{acc.total}",
                "정확도 후": f"{acc_after.hits}/{acc_after.total}",
                "인지 정확도": f"{acc} → {acc_after}",
                "정확도 p": ", ".join(f"{p:.2g}" for p in _p_values(row["정확도 p"])) or "-",
                "정확도 개선/악화 쌍": f"{row['정확도 개선 쌍']}/{row['정확도 악화 쌍']}",
                "정확도 유의": _mark(row, "정확도 p", "정확도 개선 쌍", "정확도 악화 쌍"),
                "채택 전": f"{ado.hits}/{ado.total}",
                "채택 후": f"{ado_after.hits}/{ado_after.total}",
                "채택률": f"{ado} → {ado_after}",
                "채택 p": ", ".join(f"{p:.2g}" for p in _p_values(row["채택 p"])) or "-",
                "채택 유의": _mark(row, "채택 p", "채택 개선 쌍", "채택 악화 쌍"),
            }
        )
    return rows


def total_line(rows: list[dict[str, str]]) -> str:
    def pooled(column: str) -> Rate:
        total = Rate(0, 0)
        for row in rows:
            hits, _, count = row[column].partition("/")
            total = total.plus(Rate(int(hits), int(count)))
        return total

    acc = f"{pooled('정확도 전')} → {pooled('정확도 후')}"
    ado = f"{pooled('채택 전')} → {pooled('채택 후')}"
    acc_sig = sum(row["정확도 유의"] == "O" for row in rows)
    ado_sig = sum(row["채택 유의"] == "O" for row in rows)
    line = (
        f"합계 {len(rows)}개: 인지 정확도 {acc} (유의 {acc_sig}개), 채택률 {ado} (유의 {ado_sig}개)"
    )
    if any("?" in (row["정확도 유의"], row["채택 유의"]) for row in rows):
        line += ". ?: 질의가 여러 개라 CSV의 합친 쌍으로는 유의 여부를 가릴 수 없음"
    return line


def effect_rows(pages: list[Page]) -> list[dict[str, str]]:
    """Per fix type over every page where it applied: pooled paired rates and flips."""
    tests: dict[str, list[PairedTest]] = {}
    for page in pages:
        report = load(page, EFFECTS_FILE, EffectsReport)
        for effect in report.effects if report else ():
            if effect.applied and effect.accuracy is not None and effect.accuracy.pairs > 0:
                tests.setdefault(effect.fix_type, []).append(effect.accuracy)
    rows = []
    for fix_type, found in tests.items():
        pairs = sum(test.pairs for test in found)
        before = sum((test.before_rate or 0) * test.pairs for test in found) / pairs
        after = sum((test.after_rate or 0) * test.pairs for test in found) / pairs
        rows.append(
            {
                "수정 유형": fix_type,
                "적용 페이지": str(len(found)),
                "인지 정확도": f"{before:.0%} → {after:.0%}",
                "개선/악화 쌍": flips(found),
                "유의한 페이지": str(sum(significant([test]) for test in found)),
            }
        )
    return rows


def markdown(rows: list[dict[str, str]], columns: list[str]) -> str:
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    lines += ["| " + " | ".join(row[column] for column in columns) + " |" for row in rows]
    return "\n".join(lines)


def report(pages: list[Page], exported: Path = EXPORTED) -> tuple[str, list[dict[str, str]]]:
    shown = ["번호", "쇼핑몰", "인지 정확도", "정확도 p", "정확도 개선/악화 쌍", "채택률", "채택 p"]
    low, mid, effects = main_rows(pages, MAIN_FILE), main_rows(pages, MID_FILE), effect_rows(pages)
    parts = [f"평가 페이지 {len(pages)}개 중 본실험 결과 {len(low)}개, 중급 모델 {len(mid)}개"]
    if not low:
        low = exported_rows(exported, {page.url for page in pages})
        if low:
            parts += [f"결과 파일이 없어 본실험 표는 {exported.name}의 {len(low)}개로 만듭니다."]
    for title, rows in (("본실험 (저가 모델)", low), ("중급 모델 확인", mid)):
        if rows:
            model = rows[0]["모델"]
            parts += [f"\n## {title}: {model}\n", markdown(rows, shown), "", total_line(rows)]
    if effects:
        parts += ["\n## 수정 유형별 효과 (그 수정만 적용, 인지 정확도)\n"]
        parts += [markdown(effects, list(effects[0]))]
    return "\n".join(parts), low + mid


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshots", type=Path, default=ROOT / "data" / "eval")
    parser.add_argument("--pages", type=Path, default=ROOT / "eval" / "eval_set.csv")
    parser.add_argument("--csv", type=Path, help="본실험·중급 모델 수치를 CSV로도 저장")
    args = parser.parse_args()
    if args.csv and args.csv.resolve() == EXPORTED.resolve():
        print(f"{EXPORTED.name}은 export_main_results.py가 쓰는 파일입니다.", file=sys.stderr)
        return 2

    text, rows = report(read_pages(args.pages, args.snapshots))
    print(text)
    if not rows:
        print("결과 파일(comparison.json)도 main_results.csv도 없습니다.", file=sys.stderr)
        return 1
    if args.csv:
        with args.csv.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"\nCSV 저장: {args.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
