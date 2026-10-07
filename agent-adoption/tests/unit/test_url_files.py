from pathlib import Path

from agent_adoption.url_files import read_urls_file


def write(tmp_path: Path, text: str, name: str = "urls.csv") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_reads_the_url_column_of_a_csv(tmp_path: Path) -> None:
    path = write(tmp_path, "번호,URL,몰\n1,https://a.com/1,A몰\n2,,B몰\n3,https://c.com/3,C몰\n")
    assert read_urls_file(path) == ["https://a.com/1", "https://c.com/3"]


def test_header_match_ignores_case_and_bom(tmp_path: Path) -> None:
    path = tmp_path / "export.csv"
    path.write_text("﻿url,memo\nhttps://a.com/1,메모\n", encoding="utf-8")
    assert read_urls_file(path) == ["https://a.com/1"]


def test_reads_tab_separated_exports(tmp_path: Path) -> None:
    path = write(tmp_path, "몰\tURL\nA몰\thttps://a.com/1\n", name="urls.tsv")
    assert read_urls_file(path) == ["https://a.com/1"]


def test_plain_text_is_one_url_per_line_with_comments(tmp_path: Path) -> None:
    path = write(tmp_path, "# 개발용\nhttps://a.com/1\n\n  https://b.com/2  \n", name="urls.txt")
    assert read_urls_file(path) == ["https://a.com/1", "https://b.com/2"]


def test_empty_file_has_no_urls(tmp_path: Path) -> None:
    assert read_urls_file(write(tmp_path, "")) == []


def test_reads_excel_csv_saved_in_cp949(tmp_path: Path) -> None:
    path = tmp_path / "excel.csv"
    path.write_bytes("번호,URL\n1,https://a.com/상품\n".encode("cp949"))
    assert read_urls_file(path) == ["https://a.com/상품"]


def test_finds_the_header_row_below_sheet_title_rows(tmp_path: Path) -> None:
    path = tmp_path / "eval.csv"
    path.write_text(
        "평가셋 후보,,\n작성: 팀원,,\n,,\nNo.,쇼핑몰,URL\n1,무신사,https://a.com/1\n2,컬리,https://b.com/2\n",
        encoding="utf-8",
    )
    assert read_urls_file(path) == ["https://a.com/1", "https://b.com/2"]
