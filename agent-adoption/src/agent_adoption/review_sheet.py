"""정답 검수 sheet: export extracted ground truth for people to check, import their marks.

Columns follow the plan's sheet (페이지 번호, 항목, 자동 추출 값, 실제 값, 일치(O/X),
비고), plus URL, key and 질문 so a filled-in sheet maps back to the truth files.
Reviewers mark 일치 O (correct) or X; X with 실제 값 corrects the value, X without
it drops the item (the page does not say that).
"""

import csv
import io
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from agent_adoption.models import Fact, GroundTruth
from agent_adoption.store import save_model, truth_path
from agent_adoption.url_files import read_sheet_text

REVIEW_COLUMNS = (
    "페이지 번호",
    "항목",
    "자동 추출 값",
    "실제 값",
    "일치(O/X)",
    "비고",
    "URL",
    "key",
    "질문",
)
_CORRECT_MARKS = frozenset({"o", "○", "y", "yes"})
_WRONG_MARKS = frozenset({"x", "\u00d7", "n", "no"})  # \u00d7: multiplication sign


@dataclass(frozen=True)
class ExportSummary:
    rows: int
    missing: tuple[str, ...]  # pages in the order list without a truth file


@dataclass(frozen=True)
class ImportSummary:
    confirmed: int
    corrected: int
    dropped: int
    warnings: tuple[str, ...]


def export_review(
    truth_dir: Path, out: Path, *, page_order: Sequence[str] | None = None
) -> ExportSummary:
    """Write the review CSV. Pages are numbered by `page_order` (e.g. the eval set's
    URL list) or, without it, by the truth files' order."""
    truths = _load_truths(truth_dir, page_order)
    rows = [
        _row(number, truth, fact)
        for number, truth in enumerate(truths.values(), start=1)
        if truth is not None
        for fact in truth.facts
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as file:  # BOM: opens in Excel
        writer = csv.DictWriter(file, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    missing = tuple(url for url, truth in truths.items() if truth is None)
    return ExportSummary(rows=len(rows), missing=missing)


def import_review(sheet: Path, truth_dir: Path) -> ImportSummary:
    rows = _read_sheet(sheet)
    counts = {"confirmed": 0, "corrected": 0, "dropped": 0}
    warnings: list[str] = []
    for url in dict.fromkeys(row["URL"] for row in rows):
        path = truth_path(truth_dir, url)
        if not path.is_file():
            warnings.append(f"정답 파일이 없습니다: {url}")
            continue
        truth = GroundTruth.model_validate_json(path.read_text(encoding="utf-8"))
        page_rows = [row for row in rows if row["URL"] == url]
        updated, page_warnings = _apply(truth, page_rows, counts)
        warnings.extend(page_warnings)
        if updated != truth:
            save_model(path.parent, path.name, updated)
    return ImportSummary(**counts, warnings=tuple(warnings))


def _load_truths(
    truth_dir: Path, page_order: Sequence[str] | None
) -> dict[str, GroundTruth | None]:
    if page_order is None:
        loaded = [_read_truth(path) for path in sorted(truth_dir.glob("*.json"))]
        return {truth.url: truth for truth in loaded}
    return {url: _maybe_truth(truth_path(truth_dir, url)) for url in page_order}


def _maybe_truth(path: Path) -> GroundTruth | None:
    return _read_truth(path) if path.is_file() else None


def _read_truth(path: Path) -> GroundTruth:
    return GroundTruth.model_validate_json(path.read_text(encoding="utf-8"))


def _row(number: int, truth: GroundTruth, fact: Fact) -> dict[str, str]:
    return {
        "페이지 번호": str(number),
        "항목": fact.label,
        "자동 추출 값": fact.value,
        "실제 값": "",
        "일치(O/X)": "O" if fact.reviewed else "",
        "비고": "이미지에서 읽음" if fact.from_image else "",
        "URL": truth.url,
        "key": fact.key,
        "질문": fact.question,
    }


def _read_sheet(sheet: Path) -> list[dict[str, str]]:
    rows = list(csv.DictReader(io.StringIO(read_sheet_text(sheet.read_bytes()), newline="")))
    needed = {"URL", "key", "자동 추출 값", "실제 값", "일치(O/X)"}
    if rows and not needed <= set(rows[0]):
        raise ValueError(f"검수 시트에 열이 없습니다: {', '.join(sorted(needed - set(rows[0])))}")
    return [{name: (row.get(name) or "").strip() for name in needed} for row in rows]


def _apply(
    truth: GroundTruth, rows: list[dict[str, str]], counts: dict[str, int]
) -> tuple[GroundTruth, list[str]]:
    keys = [row["key"] for row in rows]
    duplicated = sorted({key for key in keys if keys.count(key) > 1})
    warnings = [
        f"{truth.url}: 없는 항목 {key}" for key in dict.fromkeys(keys) if key not in truth.fact_keys
    ]
    warnings += [f"{truth.url}: {key} 행이 중복되어 반영하지 않음" for key in duplicated]
    marks = {row["key"]: row for row in rows if row["key"] not in duplicated}
    facts: list[Fact] = []
    for fact in truth.facts:
        kept, outcome = _decide(fact, marks.get(fact.key))
        if outcome in counts:
            counts[outcome] += 1
        elif outcome:
            warnings.append(f"{truth.url}: {fact.key} {outcome}")
        facts.extend([kept] if kept is not None else [])
    return truth.updated(facts=tuple(facts)), warnings


def _decide(fact: Fact, row: dict[str, str] | None) -> tuple[Fact | None, str | None]:
    """The fact after one sheet row, and a count name or a warning (None: unchanged)."""
    mark = row["일치(O/X)"].lower() if row else ""
    if row is None or not mark:
        return fact, None
    if mark not in _CORRECT_MARKS | _WRONG_MARKS:
        return fact, f"일치 표시를 알 수 없음 ({mark})"
    if fact.reviewed and row["실제 값"] and fact.value == row["실제 값"]:
        return fact, None  # this correction was already imported
    if row["자동 추출 값"] != fact.value:
        return (
            fact,
            f"시트를 만든 뒤 값이 바뀌어 반영하지 않음 ({row['자동 추출 값']} → {fact.value})",
        )
    if mark in _CORRECT_MARKS:
        return fact.updated(reviewed=True), "confirmed"
    if row["실제 값"]:
        return fact.updated(value=row["실제 값"], reviewed=True), "corrected"
    return None, "dropped"
