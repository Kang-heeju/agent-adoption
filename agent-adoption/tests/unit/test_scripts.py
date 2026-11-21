"""The analysis scripts under scripts/: what they print must match the numbers they read."""

import csv
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

from agent_adoption.models import Fact, FactCategory, GroundTruth, QuerySet, SearchQuery
from agent_adoption.store import truth_path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
URL = "https://shop.example/p/1"
MAIN_COLUMNS = (
    "번호",
    "쇼핑몰",
    "URL",
    "정답 수 전",
    "정답 수 후",
    "채점 문항 수",
    "정확도 개선 쌍",
    "정확도 악화 쌍",
    "정확도 p",
    "추천 수 전",
    "추천 수 후",
    "채택 시행",
    "채택 개선 쌍",
    "채택 악화 쌍",
    "채택 p",
    "인지 정확도 전(%)",
    "인지 정확도 후(%)",
    "채택률 전(%)",
    "채택률 후(%)",
)


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"scripts_{name}", SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


summarize = load("summarize_experiment")
plot = load("plot_main_results")
public = load("export_public_eval_set")


def main_csv(path: Path, **changed: str) -> Path:
    row = dict.fromkeys(MAIN_COLUMNS, "0") | {
        "번호": "1",
        "쇼핑몰": "가게 (Shop)",
        "URL": URL,
        "채점 문항 수": "30",
        "채택 시행": "60",
        "정확도 p": "1",
        "채택 p": "1",
    }
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=MAIN_COLUMNS)
        writer.writeheader()
        writer.writerow(row | changed)
    return path


@pytest.mark.parametrize(
    ("p_values", "improved", "worsened", "expected"),
    [
        ("0.001", "20", "2", True),
        ("0.2", "20", "10", False),
        ("0.001", "2", "20", False),  # significant, but it got worse
        ("", "0", "0", False),
        # Two queries: 20/10 at p=0.099 and 0/6 at p=0.031. The pairs are pooled in the CSV,
        # so the significant test cannot be told from the one that improved.
        ("0.0987 / 0.03125", "20", "16", None),
    ],
)
def test_significance_from_the_csv_is_claimed_only_for_a_single_test(
    p_values: str, improved: str, worsened: str, expected: bool | None
) -> None:
    assert summarize.csv_significant(p_values, improved, worsened) is expected
    assert plot.csv_significant(p_values, improved, worsened) is expected


def test_pooled_queries_are_marked_unknown_not_improved(tmp_path: Path) -> None:
    changed = {"채택 p": "0.0987 / 0.03125", "채택 개선 쌍": "20", "채택 악화 쌍": "16"}
    source = main_csv(tmp_path / "main.csv", **changed)
    rows = summarize.exported_rows(source, {URL})
    assert rows[0]["채택 유의"] == "?" and rows[0]["정확도 유의"] == ""
    assert plot.read_pages(source)[0].adoption.significant is False


def test_the_exported_csv_stands_in_only_for_the_pages_asked_for(tmp_path: Path) -> None:
    source = main_csv(tmp_path / "main.csv")
    assert [row["번호"] for row in summarize.exported_rows(source, {URL})] == ["1"]
    assert summarize.exported_rows(source, {"https://other.example/p/9"}) == []
    other = [summarize.Page("999", "다른 가게", "https://other.example/p/9", None)]
    text, rows = summarize.report(other, exported=source)
    assert rows == [] and "가게" not in text.replace("다른 가게", "")


def test_the_public_list_keeps_every_query_of_a_page(tmp_path: Path) -> None:
    truth_dir, queries_dir = tmp_path / "truth", tmp_path / "queries"
    fact = Fact(key="name", label="상품명", value="두유", category=FactCategory.NAME, question="?")
    truth = GroundTruth(url=URL, facts=(fact,))
    queries = QuerySet(
        url=URL,
        queries=(
            SearchQuery(text="두유 추천해줘", search_terms="두유"),
            SearchQuery(text="무가당 두유 추천해줘", search_terms="무가당 두유"),
        ),
    )
    for path, model in (
        (truth_path(truth_dir, URL), truth),
        (truth_path(queries_dir, URL), queries),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(model.model_dump_json(), encoding="utf-8")
    page = {"번호": "1", "쇼핑몰": "가게", "URL": URL}
    rows = public.page_rows(page, truth_dir, queries_dir)
    assert [row["질의"] for row in rows] == ["두유 추천해줘", "무가당 두유 추천해줘"]
    assert [row["검색어"] for row in rows] == ["두유", "무가당 두유"]
    assert {row["정답"] for row in rows} == {"두유"}
