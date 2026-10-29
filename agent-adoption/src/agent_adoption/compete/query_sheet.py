"""질의 검수 sheet: export generated queries for people to judge, import their marks.

Columns follow the plan's sheet (페이지 번호, 자동 생성 질의, 자연스러움(O/X),
수정 제안) plus URL, 검색어 and 근거. O confirms a query; X with 수정 제안 replaces it;
X without a suggestion drops it; a blank mark changes nothing. An edited 검색어 is
what gets searched; a replaced question whose 검색어 was not edited searches by
the question itself (the old terms carried the old question's conditions).
"""

import csv
import io
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from agent_adoption.models import QuerySet, SearchQuery
from agent_adoption.store import save_model, truth_path
from agent_adoption.url_files import read_sheet_text

QUERY_COLUMNS = (
    "페이지 번호",
    "URL",
    "자동 생성 질의",
    "검색어",
    "자연스러움(O/X)",
    "수정 제안",
    "근거",
)
_GOOD_MARKS = frozenset({"o", "○", "y", "yes"})
_BAD_MARKS = frozenset({"x", "\u00d7", "n", "no"})


@dataclass(frozen=True)
class QueryExportSummary:
    rows: int
    missing: tuple[str, ...]


@dataclass(frozen=True)
class QueryImportSummary:
    confirmed: int
    replaced: int
    dropped: int
    warnings: tuple[str, ...]


def export_queries(
    queries_dir: Path, out: Path, *, page_order: Sequence[str] | None = None
) -> QueryExportSummary:
    sets = _load(queries_dir, page_order)
    rows = [
        {
            "페이지 번호": str(number),
            "URL": query_set.url,
            "자동 생성 질의": query.text,
            "검색어": query.search_text,
            "자연스러움(O/X)": "O" if query.reviewed else "",
            "수정 제안": "",
            "근거": query.rationale or "",
        }
        for number, query_set in enumerate(sets.values(), start=1)
        if query_set is not None
        for query in query_set.queries
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as file:  # BOM: opens in Excel
        writer = csv.DictWriter(file, fieldnames=QUERY_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return QueryExportSummary(
        rows=len(rows), missing=tuple(url for url, found in sets.items() if found is None)
    )


def import_queries(sheet: Path, queries_dir: Path) -> QueryImportSummary:
    rows = _read_sheet(sheet)
    counts = {"confirmed": 0, "replaced": 0, "dropped": 0}
    warnings: list[str] = []
    for url in dict.fromkeys(row["URL"] for row in rows):
        path = truth_path(queries_dir, url)
        if not path.is_file():
            warnings.append(f"질의 파일이 없습니다: {url}")
            continue
        query_set = QuerySet.model_validate_json(path.read_text(encoding="utf-8"))
        marks = {row["자동 생성 질의"]: row for row in rows if row["URL"] == url}
        unknown = [text for text in marks if text not in (q.text for q in query_set.queries)]
        warnings.extend(f"{url}: 없는 질의 '{text}'" for text in unknown)
        updated = _apply(query_set, marks, counts, warnings)
        if updated != query_set:
            save_model(path.parent, path.name, updated)
    return QueryImportSummary(**counts, warnings=tuple(warnings))


def _apply(
    query_set: QuerySet,
    marks: dict[str, dict[str, str]],
    counts: dict[str, int],
    warnings: list[str],
) -> QuerySet:
    kept: list[SearchQuery] = []
    for query in query_set.queries:
        row = marks.get(query.text)
        mark = row["자연스러움(O/X)"].lower() if row else ""
        if row is None or not mark:
            kept.append(query)
        elif mark in _GOOD_MARKS:
            counts["confirmed"] += 0 if query.reviewed else 1
            kept.append(query.updated(reviewed=True, search_terms=_terms(query, row)))
        elif mark in _BAD_MARKS and row["수정 제안"]:
            counts["replaced"] += 1
            terms = _terms(query, row)
            if terms == query.search_terms:
                # The old terms were written for the old question's conditions.
                terms = None
                warnings.append(
                    f"{query_set.url}: '{row['수정 제안']}'의 검색어를 고치지 않아 "
                    "질문 문장으로 검색합니다 (검색어 열을 고치면 그것으로 검색)"
                )
            kept.append(
                query.updated(
                    text=row["수정 제안"],
                    search_terms=terms,
                    rationale="검수자 수정",
                    reviewed=True,
                )
            )
        elif mark in _BAD_MARKS:
            counts["dropped"] += 1
        else:
            warnings.append(f"{query_set.url}: 자연스러움 표시를 알 수 없음 ({mark})")
            kept.append(query)
    return query_set.updated(queries=tuple(kept))


def _terms(query: SearchQuery, row: dict[str, str]) -> str | None:
    """The sheet's 검색어 if the reviewer edited it, else the query's own."""
    edited = (row.get("검색어") or "").strip()
    return edited if edited and edited != query.search_text else query.search_terms


def _load(queries_dir: Path, page_order: Sequence[str] | None) -> dict[str, QuerySet | None]:
    if page_order is None:
        loaded = [_read(path) for path in sorted(queries_dir.glob("*.json"))]
        return {query_set.url: query_set for query_set in loaded}
    paths = {url: truth_path(queries_dir, url) for url in page_order}
    return {url: _read(path) if path.is_file() else None for url, path in paths.items()}


def _read(path: Path) -> QuerySet:
    return QuerySet.model_validate_json(path.read_text(encoding="utf-8"))


def _read_sheet(sheet: Path) -> list[dict[str, str]]:
    rows = list(csv.DictReader(io.StringIO(read_sheet_text(sheet.read_bytes()), newline="")))
    needed = {"URL", "자동 생성 질의", "자연스러움(O/X)", "수정 제안"}
    if rows and not needed <= set(rows[0]):
        raise ValueError(
            f"질의 검수 시트에 열이 없습니다: {', '.join(sorted(needed - set(rows[0])))}"
        )
    kept = (*needed, "검색어")  # 검색어 is optional: older sheets lack it
    return [{name: (row.get(name) or "").strip() for name in kept} for row in rows]
