import csv
from pathlib import Path

import pytest

from agent_adoption.compete.query_sheet import QUERY_COLUMNS, export_queries, import_queries
from agent_adoption.models import QuerySet, SearchQuery
from agent_adoption.store import find_queries, save_model, truth_path

URL_A = "https://a.example.com/p/1"
URL_B = "https://b.example.com/p/2"


def save(queries_dir: Path, url: str, *texts: str) -> None:
    query_set = QuerySet(
        url=url, queries=tuple(SearchQuery(text=text, search_terms="검색어") for text in texts)
    )
    path = truth_path(queries_dir, url)
    save_model(path.parent, path.name, query_set)


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def write(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=QUERY_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def test_round_trip_confirms_replaces_and_drops(tmp_path: Path) -> None:
    queries_dir = tmp_path / "queries"
    save(queries_dir, URL_A, "두유 추천", "2만원대 두유 24개입")
    save(queries_dir, URL_B, "캠핑 스피커")
    sheet = tmp_path / "sheet.csv"

    summary = export_queries(queries_dir, sheet, page_order=[URL_B, URL_A, "https://none/"])
    rows = read(sheet)
    assert summary.rows == 3 and summary.missing == ("https://none/",)
    assert [row["페이지 번호"] for row in rows] == ["1", "2", "2"]

    rows[0]["자연스러움(O/X)"] = "O"
    rows[1]["자연스러움(O/X)"] = "X"
    rows[1]["수정 제안"] = "두유 대용량 추천해줘"
    rows[2]["자연스러움(O/X)"] = "x"
    write(sheet, rows)

    result = import_queries(sheet, queries_dir)
    assert (result.confirmed, result.replaced, result.dropped) == (1, 1, 1)
    a = find_queries(URL_A, queries_dir)
    b = find_queries(URL_B, queries_dir)
    # The old 검색어 was written for the old question: search by the new question.
    assert a is not None and [(q.text, q.search_terms, q.reviewed) for q in a.queries] == [
        ("두유 대용량 추천해줘", None, True)
    ]
    assert any("검색어를 고치지 않아" in warning for warning in result.warnings)
    assert b is not None and b.queries[0].reviewed


def test_edited_search_terms_are_what_gets_searched(tmp_path: Path) -> None:
    queries_dir = tmp_path / "queries"
    save(queries_dir, URL_A, "10만원 이하 스피커 추천", "캠핑 스피커")
    sheet = tmp_path / "sheet.csv"
    export_queries(queries_dir, sheet)
    rows = read(sheet)
    rows[0].update({"자연스러움(O/X)": "X", "수정 제안": "3만원 이하 스피커 추천"})
    rows[0]["검색어"] = "3만원 이하 블루투스 스피커"
    rows[1].update({"자연스러움(O/X)": "O", "검색어": "캠핑용 블루투스 스피커"})
    write(sheet, rows)

    result = import_queries(sheet, queries_dir)
    a = find_queries(URL_A, queries_dir)
    assert a is not None and [(q.text, q.search_text) for q in a.queries] == [
        ("3만원 이하 스피커 추천", "3만원 이하 블루투스 스피커"),
        ("캠핑 스피커", "캠핑용 블루투스 스피커"),
    ]
    assert result.warnings == ()


def test_import_warns_about_unknown_pages_queries_and_marks(tmp_path: Path) -> None:
    queries_dir = tmp_path / "queries"
    save(queries_dir, URL_A, "두유 추천")
    sheet = tmp_path / "sheet.csv"
    blank = dict.fromkeys(QUERY_COLUMNS, "")
    write(
        sheet,
        [
            {**blank, "URL": URL_A, "자동 생성 질의": "두유 추천", "자연스러움(O/X)": "?"},
            {**blank, "URL": URL_A, "자동 생성 질의": "없는 질의", "자연스러움(O/X)": "O"},
            {**blank, "URL": URL_B, "자동 생성 질의": "x", "자연스러움(O/X)": "O"},
        ],
    )
    result = import_queries(sheet, queries_dir)
    assert len(result.warnings) == 3
    assert (result.confirmed, result.replaced, result.dropped) == (0, 0, 0)


def test_export_without_order_and_import_of_a_bad_sheet(tmp_path: Path) -> None:
    queries_dir = tmp_path / "queries"
    save(queries_dir, URL_A, "두유 추천")
    assert export_queries(queries_dir, tmp_path / "all.csv").rows == 1
    bad = tmp_path / "bad.csv"
    bad.write_text("URL,질의\nx,y\n", encoding="utf-8")
    with pytest.raises(ValueError, match="열이 없습니다"):
        import_queries(bad, queries_dir)
