"""One page end to end: ground truth -> static check -> comprehension accuracy.

Each step records its own failure in `AnalysisResult.errors` and the rest still
run: without a model, the static check alone is still a result.
"""

import uuid
from datetime import UTC, datetime
from pathlib import Path

from agent_adoption.checks.report import run_static_check
from agent_adoption.config import MeasureConfig
from agent_adoption.measure.accuracy import measure_accuracy
from agent_adoption.measure.llm import LlmClient, LlmError
from agent_adoption.measure.truth_extraction import extract_ground_truth
from agent_adoption.models import AnalysisResult, GroundTruth, MeasurementSet, PageSnapshot
from agent_adoption.store import (
    ANALYSIS_FILE,
    STATIC_CHECK_FILE,
    find_truth,
    save_model,
    truth_path,
)

NO_MODEL = "ANTHROPIC_API_KEY가 없어 정답 추출과 인지 정확도 측정을 건너뛰었습니다."


async def analyze_page(
    directory: Path,
    snapshot: PageSnapshot,
    truth_dir: Path,
    config: MeasureConfig,
    llm: LlmClient | None,
) -> AnalysisResult:
    errors: list[str] = []
    truth = find_truth(snapshot, truth_dir)
    if llm is None:
        errors.append(NO_MODEL)
    elif truth is None:
        truth = await _extract(directory, snapshot, truth_dir, config, llm, errors)
    static_check = run_static_check(directory, snapshot, truth)
    save_model(directory, STATIC_CHECK_FILE, static_check)
    accuracy = None
    if llm is not None and truth is not None:
        accuracy = await measure_accuracy(directory, snapshot, truth, llm, config)
    result = AnalysisResult(
        run_id=uuid.uuid4().hex[:12],
        url=snapshot.url,
        created_at=datetime.now(UTC),
        snapshot=snapshot,
        static_check=static_check,
        ground_truth=truth,
        baseline=MeasurementSet(accuracy=accuracy) if accuracy is not None else None,
        errors=tuple(errors),
    )
    save_model(directory, ANALYSIS_FILE, result)
    return result


async def _extract(
    directory: Path,
    snapshot: PageSnapshot,
    truth_dir: Path,
    config: MeasureConfig,
    llm: LlmClient,
    errors: list[str],
) -> GroundTruth | None:
    try:
        truth = await extract_ground_truth(directory, snapshot, llm, config)
    except (ValueError, LlmError) as exc:
        errors.append(f"정답 추출 실패: {exc}")
        return None
    target = truth_path(truth_dir, snapshot.url)
    save_model(target.parent, target.name, truth)
    return truth
