from pathlib import Path
from typing import Any

from agent_adoption.config import MeasureConfig
from agent_adoption.measure.analysis import analyze_page
from agent_adoption.models import AnalysisResult
from agent_adoption.store import (
    ANALYSIS_FILE,
    STATIC_CHECK_FILE,
    find_truth,
    save_model,
    truth_path,
)

from ..pages import PageBuilder, fact, truth
from .fakes import FakeLlm

RAW = "<html><head><title>두유</title></head><body><p>판매가 16,990원</p></body></html>"
RENDERED = "두유 판매가 16,990원 용량 190mL"


def respond(request: Any) -> dict[str, Any]:
    if "facts" in request.schema["properties"]:
        return {
            "facts": [
                {
                    "key": "sale_price",
                    "label": "판매가",
                    "value": "16,990원",
                    "category": "price",
                    "question": "판매가는?",
                    "from_image": False,
                },
                {
                    "key": "volume",
                    "label": "용량",
                    "value": "190mL",
                    "category": "spec",
                    "question": "용량은?",
                    "from_image": False,
                },
            ]
        }
    return {
        # q1, q2: the questions in ground-truth order (sale_price, volume)
        "answers": [{"key": "q1", "answer": "16,990원"}, {"key": "q2", "answer": None}]
    }


async def test_runs_every_step_and_saves_the_result(pages: PageBuilder, tmp_path: Path) -> None:
    directory, snapshot = pages.build(RAW, RENDERED)
    truth_dir = tmp_path / "truth"

    result = await analyze_page(directory, snapshot, truth_dir, MeasureConfig(), FakeLlm(respond))

    assert result.ground_truth is not None and len(result.ground_truth.facts) == 2
    assert find_truth(snapshot, truth_dir) == result.ground_truth  # saved for review
    assert result.static_check is not None
    assert {loc.fact_key for loc in result.static_check.fact_locations} == {"sale_price", "volume"}
    assert result.baseline is not None and result.baseline.accuracy is not None
    assert result.baseline.accuracy.accuracy == 0.5
    assert result.errors == ()
    saved = AnalysisResult.model_validate_json((directory / ANALYSIS_FILE).read_text("utf-8"))
    assert saved == result
    assert (directory / STATIC_CHECK_FILE).exists()


async def test_existing_ground_truth_is_reused_not_re_extracted(
    pages: PageBuilder, tmp_path: Path
) -> None:
    directory, snapshot = pages.build(RAW, RENDERED)
    target = truth_path(tmp_path, snapshot.url)
    save_model(target.parent, target.name, truth(fact("sale_price", "16,990원")))
    llm = FakeLlm(respond)

    result = await analyze_page(directory, snapshot, tmp_path, MeasureConfig(), llm)

    assert len(llm.requests) == 1  # answering only
    assert result.ground_truth == truth(fact("sale_price", "16,990원"))


async def test_without_a_model_only_the_static_check_runs(
    pages: PageBuilder, tmp_path: Path
) -> None:
    directory, snapshot = pages.build(RAW, RENDERED)
    result = await analyze_page(directory, snapshot, tmp_path, MeasureConfig(), None)
    assert result.static_check is not None
    assert result.ground_truth is None and result.baseline is None
    assert result.errors and "ANTHROPIC_API_KEY" in result.errors[0]


async def test_a_failed_extraction_is_recorded_and_the_rest_still_runs(
    pages: PageBuilder, tmp_path: Path
) -> None:
    directory, snapshot = pages.build(RAW, RENDERED)
    llm = FakeLlm(respond, fail_with=["모델 호출 실패 (HTTP 529)"])
    result = await analyze_page(directory, snapshot, tmp_path, MeasureConfig(), llm)
    assert result.static_check is not None
    assert result.ground_truth is None
    assert any("HTTP 529" in error for error in result.errors)
