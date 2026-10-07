import csv
from pathlib import Path

import pytest

from agent_adoption.models import Fact, FactCategory, GroundTruth
from agent_adoption.review_sheet import REVIEW_COLUMNS, export_review, import_review
from agent_adoption.store import save_model, truth_path

URL_A = "https://shop.example.com/goods/1"
URL_B = "https://mall.example.com/p/2"


def fact(key: str, value: str, *, from_image: bool = False) -> Fact:
    return Fact(
        key=key,
        label=f"{key} 라벨",
        value=value,
        category=FactCategory.SPEC,
        question=f"{key}는?",
        from_image=from_image,
    )


@pytest.fixture
def truth_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "truth"
    for url, facts in (
        (URL_A, (fact("sale_price", "16,990원"), fact("output", "10W", from_image=True))),
        (URL_B, (fact("volume", "190mL"),)),
    ):
        path = truth_path(directory, url)
        save_model(path.parent, path.name, GroundTruth(url=url, facts=facts, extractor_model="m"))
    return directory


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def load(truth_dir: Path, url: str) -> GroundTruth:
    return GroundTruth.model_validate_json(truth_path(truth_dir, url).read_text(encoding="utf-8"))


def test_export_uses_the_review_sheet_columns_and_numbers_pages(
    truth_dir: Path, tmp_path: Path
) -> None:
    out = tmp_path / "review.csv"
    exported = export_review(truth_dir, out, page_order=[URL_B, URL_A])
    rows = read_rows(out)
    assert exported.rows == 3 and exported.missing == ()
    assert list(rows[0])[:6] == [
        "페이지 번호",
        "항목",
        "자동 추출 값",
        "실제 값",
        "일치(O/X)",
        "비고",
    ]
    assert [(row["페이지 번호"], row["key"]) for row in rows] == [
        ("1", "volume"),
        ("2", "sale_price"),
        ("2", "output"),
    ]
    assert rows[2]["비고"] == "이미지에서 읽음"
    assert rows[1]["실제 값"] == "" and rows[1]["일치(O/X)"] == ""


def test_export_reports_pages_without_ground_truth(truth_dir: Path, tmp_path: Path) -> None:
    exported = export_review(truth_dir, tmp_path / "r.csv", page_order=[URL_A, "https://x.com/1"])
    assert exported.missing == ("https://x.com/1",)


def test_import_applies_marks_and_corrections(truth_dir: Path, tmp_path: Path) -> None:
    sheet = tmp_path / "review.csv"
    export_review(truth_dir, sheet, page_order=[URL_A, URL_B])
    rows = read_rows(sheet)
    marks = {"sale_price": ("o", ""), "output": ("X", "12W"), "volume": ("X", "")}
    for row in rows:
        row["일치(O/X)"], row["실제 값"] = marks[row["key"]]
    write_rows(sheet, rows)

    imported = import_review(sheet, truth_dir)

    a, b = load(truth_dir, URL_A), load(truth_dir, URL_B)
    assert [(f.key, f.value, f.reviewed) for f in a.facts] == [
        ("sale_price", "16,990원", True),
        ("output", "12W", True),
    ]
    assert b.facts == ()  # marked wrong with no real value: the item is dropped
    assert (imported.confirmed, imported.corrected, imported.dropped) == (1, 1, 1)
    assert imported.warnings == ()


def test_import_leaves_unmarked_rows_alone_and_warns_about_unknown_ones(
    truth_dir: Path, tmp_path: Path
) -> None:
    sheet = tmp_path / "review.csv"
    rows = [
        dict.fromkeys(REVIEW_COLUMNS, "") | {"URL": URL_A, "key": "sale_price"},
        dict.fromkeys(REVIEW_COLUMNS, "") | {"URL": URL_A, "key": "nope", "일치(O/X)": "O"},
        dict.fromkeys(REVIEW_COLUMNS, "")
        | {"URL": "https://x.com/1", "key": "a", "일치(O/X)": "O"},
        dict.fromkeys(REVIEW_COLUMNS, "") | {"URL": URL_A, "key": "output", "일치(O/X)": "?"},
    ]
    write_rows(sheet, rows)
    before = load(truth_dir, URL_A)

    imported = import_review(sheet, truth_dir)

    assert load(truth_dir, URL_A) == before
    assert len(imported.warnings) == 3


def test_import_rejects_a_sheet_without_the_needed_columns(tmp_path: Path) -> None:
    sheet = tmp_path / "bad.csv"
    sheet.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="URL"):
        import_review(sheet, tmp_path)


def test_import_reads_a_sheet_saved_by_korean_excel(truth_dir: Path, tmp_path: Path) -> None:
    sheet = tmp_path / "review.csv"
    export_review(truth_dir, sheet, page_order=[URL_B])
    rows = read_rows(sheet)
    rows[0]["일치(O/X)"] = "O"
    with sheet.open("w", encoding="cp949", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    assert import_review(sheet, truth_dir).confirmed == 1


def test_marks_for_a_value_that_has_since_changed_are_not_applied(
    truth_dir: Path, tmp_path: Path
) -> None:
    sheet = tmp_path / "review.csv"
    export_review(truth_dir, sheet, page_order=[URL_B])
    rows = read_rows(sheet)
    rows[0]["일치(O/X)"] = "O"
    write_rows(sheet, rows)
    path = truth_path(truth_dir, URL_B)  # re-extracted after the sheet went out
    renewed = GroundTruth(url=URL_B, facts=(fact("volume", "200mL"),), extractor_model="m")
    save_model(path.parent, path.name, renewed)

    imported = import_review(sheet, truth_dir)

    assert load(truth_dir, URL_B) == renewed
    assert imported.confirmed == 0
    assert any("200mL" in warning for warning in imported.warnings)


def test_duplicate_rows_for_one_item_are_not_applied(truth_dir: Path, tmp_path: Path) -> None:
    sheet = tmp_path / "review.csv"
    export_review(truth_dir, sheet, page_order=[URL_B])
    [row] = read_rows(sheet)
    write_rows(sheet, [row | {"일치(O/X)": "O"}, row | {"일치(O/X)": "X", "실제 값": "1L"}])

    imported = import_review(sheet, truth_dir)

    assert not load(truth_dir, URL_B).facts[0].reviewed
    assert any("중복" in warning for warning in imported.warnings)


def test_importing_the_same_sheet_twice_changes_nothing_more(
    truth_dir: Path, tmp_path: Path
) -> None:
    sheet = tmp_path / "review.csv"
    export_review(truth_dir, sheet, page_order=[URL_A])
    rows = read_rows(sheet)
    rows[1]["일치(O/X)"], rows[1]["실제 값"] = "X", "12W"
    write_rows(sheet, rows)
    import_review(sheet, truth_dir)
    once = load(truth_dir, URL_A)

    again = import_review(sheet, truth_dir)

    assert load(truth_dir, URL_A) == once
    assert again.warnings == ()
