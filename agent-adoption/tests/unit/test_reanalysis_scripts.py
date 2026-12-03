"""Re-analysis scripts: one difference per fact, and wrong answers told from no answers."""

import csv
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from agent_adoption.urls import snapshot_key

from .pages import PageBuilder

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
URL = "https://shop.example/p/1"
TRIALS = 4


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"scripts_{name}", SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


reanalyze = load("reanalyze_stats")
grading = load("grading_sensitivity")


def items(answers: dict[str, list[str | None]]) -> list[dict[str, Any]]:
    """One item per (fact, trial): the answer is right when it equals the fact's name."""
    return [
        {
            "fact_key": key,
            "trial": trial,
            "question": f"{key}?",
            "expected": key,
            "answered": answer,
            "correct": answer == key,
            "cause": "image_only",
        }
        for key, per_trial in answers.items()
        for trial, answer in enumerate(per_trial)
    ]


def adoption(adopted: list[bool]) -> list[dict[str, Any]]:
    runs = [
        {"trial": trial, "target_position": trial % 2 + 1, "adopted": flag}
        for trial, flag in enumerate(adopted)
    ]
    return [{"selected": sum(adopted), "trials": len(adopted), "runs": runs}]


def comparison() -> dict[str, Any]:
    before = {
        "price": [None] * TRIALS,  # never found
        "size": ["다른 표기"] * TRIALS,  # found, worded differently
        "name": ["name"] * TRIALS,  # always right
    }
    after = {"price": ["price"] * TRIALS, "size": ["size"] * TRIALS, "name": ["name"] * TRIALS}
    return {
        "before": {
            "accuracy": {"items": items(before)},
            "adoption": adoption([False, False, True, False]),
        },
        "after": {
            "accuracy": {"items": items(after)},
            "adoption": adoption([True, True, True, False]),
        },
        "tests": [
            {"metric": "accuracy", "p_value": 0.0078, "pairs": 12},
            {"metric": "adoption", "p_value": 0.5, "pairs": 4},
        ],
    }


@pytest.fixture
def experiment(tmp_path: Path) -> tuple[Path, Path]:
    eval_set = tmp_path / "eval_set.csv"
    with eval_set.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=("번호", "쇼핑몰", "URL"))
        writer.writeheader()
        writer.writerow({"번호": "1", "쇼핑몰": "가게", "URL": URL})
    snapshot = tmp_path / "data" / snapshot_key(URL) / "20261112T000000Z"
    snapshot.mkdir(parents=True)
    (snapshot / "comparison.json").write_text(json.dumps(comparison()), encoding="utf-8")
    return eval_set, tmp_path / "data"


def test_trials_collapse_to_one_difference_per_fact(experiment: tuple[Path, Path]) -> None:
    eval_set, data = experiment
    (page,) = reanalyze.load_pages(eval_set, data, "comparison.json")

    assert sorted(fact.diff for fact in page.facts) == [0.0, 1.0, 1.0]
    assert page.accuracy_before == pytest.approx(1 / 3)
    assert page.accuracy_after == 1.0
    # Two facts rose and none fell: 2 of the 4 sign patterns are as extreme
    assert page.fact_p == pytest.approx(0.5)
    assert page.adoption_diff == pytest.approx(0.5)
    assert page.runs == ((1, False, True), (2, False, True), (1, True, True), (2, False, False))


def test_page_rows_carry_both_tests_and_their_holm_values(experiment: tuple[Path, Path]) -> None:
    eval_set, data = experiment
    (row,) = reanalyze.page_rows(reanalyze.load_pages(eval_set, data, "comparison.json"))

    assert (row["오른 항목"], row["내린 항목"]) == ("2", "0")
    assert (row["McNemar p"], row["McNemar p (Holm)"]) == ("0.0078", "0.0078")
    assert (row["항목 단위 p"], row["채택 McNemar p"]) == ("0.5", "0.5")
    assert reanalyze.significant([row], "McNemar p") == 1
    assert reanalyze.significant([row], "항목 단위 p") == 0


def test_pages_without_the_result_file_are_left_out(experiment: tuple[Path, Path]) -> None:
    eval_set, data = experiment
    assert reanalyze.load_pages(eval_set, data, "comparison.other.json") == []


def test_spearman_follows_rank_order_and_is_undefined_for_a_constant() -> None:
    assert reanalyze.spearman([1.0, 2.0, 3.0], [10.0, 20.0, 30.0]) == pytest.approx(1.0)
    assert reanalyze.spearman([1.0, 2.0, 3.0], [3.0, 2.0, 1.0]) == pytest.approx(-1.0)
    assert reanalyze.spearman([1.0, 2.0, 3.0], [5.0, 5.0, 5.0]) is None


def test_gains_are_split_by_whether_the_agent_had_answered(experiment: tuple[Path, Path]) -> None:
    eval_set, data = experiment
    counts, wrong_answers = grading.tally(grading.load(eval_set, data, "comparison.json"))

    assert counts["pairs"] == 3 * TRIALS
    assert (counts["before correct"], counts["after correct"]) == (TRIALS, 3 * TRIALS)
    assert counts["improved, before empty"] == TRIALS
    assert counts["improved, before answered"] == TRIALS
    assert counts["before answered wrong"] == TRIALS  # the lenient bound counts these as right
    ((key, sides),) = wrong_answers.items()
    assert key[:3] == ("1", "가게", "size") and key[-1] == "다른 표기"
    assert (sides["before"], sides["after"]) == (TRIALS, 0)


def test_null_text_counts_as_no_answer() -> None:
    assert grading.answered({"answered": "9,900원"})
    assert not grading.answered({"answered": None})
    assert not grading.answered({"answered": " null "})


def test_a_fact_past_the_limit_is_delivered_only_without_the_limit(
    pages: PageBuilder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from .pages import fact, truth

    limits = load("length_limit_sensitivity")
    monkeypatch.setattr(limits, "LIMITS", (200, limits.NO_LIMIT))
    filler = "<p>" + "안내 문구입니다. " * 60 + "</p>"
    html = f"<html><body><h1>두유 950ml</h1>{filler}<p>배송비 3,000원</p></body></html>"
    directory, _ = pages.build(html, "두유 950ml 배송비 3,000원")
    (directory / limits.IMPROVED).mkdir(parents=True)
    for name in ("snapshot.json",):
        (directory / limits.IMPROVED / name).write_text(
            (directory / name).read_text(encoding="utf-8"), encoding="utf-8"
        )
    improved = html.replace("<h1>", "<p>배송비 3,000원</p><h1>")
    (directory / limits.IMPROVED / limits.RAW_FILE).write_text(improved, encoding="utf-8")
    answers = truth(fact("name", "두유 950ml"), fact("shipping", "3,000원"))

    page = limits.page_limits({"번호": "1", "쇼핑몰": "가게"}, directory, answers)

    assert page.cut and page.full_chars > 200
    assert page.delivered == (1, 2)  # the shipping fee sits past the first 200 characters
    assert page.improved_delivered == 2  # the improved copy states it at the top

    original = (directory / "webfetch.md").read_text(encoding="utf-8")
    limits.prepare([page], tmp_path / "unlimited")
    copy = tmp_path / "unlimited" / directory.parent.name / directory.name
    assert "3,000원" in (copy / "webfetch.md").read_text(encoding="utf-8")
    assert len((copy / "webfetch.md").read_text(encoding="utf-8")) == page.full_chars
    assert (copy / limits.IMPROVED / "webfetch.md").exists()
    assert (directory / "webfetch.md").read_text(encoding="utf-8") == original  # left as it was


def test_two_runs_of_the_same_page_are_paired_trial_by_trial() -> None:
    repeat = load("adoption_repeat")
    result = comparison()
    for side in ("before", "after"):
        result[side]["adoption"][0] |= {"query": "두유 추천해줘"}
    again = {"adoption": [adoption([False, True, False, False])[0] | {"query": "두유 추천해줘"}]}

    page = repeat.repeated_page({"번호": "1", "쇼핑몰": "가게"}, result, again)

    assert page is not None
    assert (page.first, page.second, page.improved, page.trials) == (1, 1, 3, 4)
    assert (page.rose, page.fell) == (1, 1)  # same count, but two trials flipped
    assert page.noise == 0.0 and page.change == pytest.approx(0.5)


def test_a_repeat_with_another_query_is_not_compared() -> None:
    repeat = load("adoption_repeat")
    result = comparison()
    for side in ("before", "after"):
        result[side]["adoption"][0] |= {"query": "두유 추천해줘"}
    other = {"adoption": [adoption([False] * 4)[0] | {"query": "다른 질의"}]}

    assert repeat.repeated_page({"번호": "1", "쇼핑몰": "가게"}, result, other) is None
