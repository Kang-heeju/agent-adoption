"""Remeasure the improved copy under the original's conditions and pair the results.

Same questions, same trial numbers, same frozen search results, same positions
(trial % slots): only the fix differs (plan rule 3). Accuracy pairs are (fact,
trial); adoption pairs are trials of one query. The exact McNemar test looks at
the pairs that flipped. A copy that failed the fact invariance check is never
measured: its numbers would not be about presentation.
"""

from collections.abc import Mapping
from pathlib import Path

from agent_adoption.compete.adoption import measure_adoption
from agent_adoption.compete.arena import current_arenas
from agent_adoption.compete.listings import competitor_listings, target_listing
from agent_adoption.config import CompeteConfig, MeasureConfig
from agent_adoption.improve.apply import ALL_FIXES, load_improvement
from agent_adoption.measure.accuracy import measure_accuracy
from agent_adoption.measure.llm import LlmClient
from agent_adoption.models import (
    AccuracyReport,
    AdoptionReport,
    Comparison,
    GroundTruth,
    MeasurementSet,
    PageSnapshot,
    PairedTest,
)
from agent_adoption.stats import mcnemar_exact
from agent_adoption.store import DEFAULT_QUERIES_DIR, load_snapshot


async def compare_snapshot(
    directory: Path,
    snapshot: PageSnapshot,
    truth: GroundTruth,
    llm: LlmClient,
    *,
    arenas_root: Path | None,
    measure: MeasureConfig,
    compete: CompeteConfig,
    variant: str = ALL_FIXES,
    queries_dir: Path = DEFAULT_QUERIES_DIR,
) -> Comparison:
    """Raises FileNotFoundError without an improved copy, ValueError for one that
    failed the invariance check or changed nothing."""
    improved_path, improvement = load_improvement(directory, variant)
    if not improvement.invariance.passed:
        raise ValueError("사실 불변 검사를 통과하지 못한 사본은 재측정하지 않습니다.")
    if not improvement.fixes:
        raise ValueError("적용된 수정이 없어 재측정할 것이 없습니다.")
    improved = load_snapshot(improved_path)
    before = await measure_set(
        directory, snapshot, truth, llm, arenas_root, measure, compete, queries_dir
    )
    after = await measure_set(
        improved_path, improved, truth, llm, arenas_root, measure, compete, queries_dir
    )
    return Comparison(
        before=before, after=after, improvement=improvement, tests=paired_tests(before, after)
    )


async def measure_set(
    directory: Path,
    snapshot: PageSnapshot,
    truth: GroundTruth,
    llm: LlmClient,
    arenas_root: Path | None,
    measure: MeasureConfig,
    compete: CompeteConfig,
    queries_dir: Path = DEFAULT_QUERIES_DIR,
) -> MeasurementSet:
    """Accuracy, and adoption over the arenas of the page's current queries."""
    accuracy = await measure_accuracy(directory, snapshot, truth, llm, measure)
    arenas = (
        current_arenas(arenas_root, snapshot.url, queries_dir) if arenas_root is not None else []
    )
    # With nobody to compete against, picking our page says nothing: do not report 100%.
    arenas = [(arena_dir, arena) for arena_dir, arena in arenas if arena.competitors]
    target = target_listing(directory, snapshot, compete.snippet_chars)
    adoption = [
        await measure_adoption(
            arena.query, competitor_listings(arena_dir, arena), target, llm, compete
        )
        for arena_dir, arena in arenas
    ]
    return MeasurementSet(accuracy=accuracy, adoption=tuple(adoption))


def paired_tests(before: MeasurementSet, after: MeasurementSet) -> tuple[PairedTest, ...]:
    tests: list[PairedTest] = []
    if before.accuracy is not None and after.accuracy is not None:
        tests.append(
            paired_test(
                "accuracy", _accuracy_outcomes(before.accuracy), _accuracy_outcomes(after.accuracy)
            )
        )
    after_by_query = {report.query: report for report in after.adoption}
    for report in before.adoption:
        other = after_by_query.get(report.query)
        if other is not None:
            tests.append(
                paired_test(
                    "adoption",
                    _adoption_outcomes(report),
                    _adoption_outcomes(other),
                    query=report.query,
                )
            )
    return tuple(tests)


def paired_test(
    metric: str,
    before: Mapping[object, bool],
    after: Mapping[object, bool],
    *,
    query: str | None = None,
) -> PairedTest:
    keys = [key for key in before if key in after]
    improved = sum(not before[key] and after[key] for key in keys)
    worsened = sum(before[key] and not after[key] for key in keys)
    return PairedTest(
        metric=metric,
        query=query,
        pairs=len(keys),
        before_rate=sum(before[key] for key in keys) / len(keys) if keys else None,
        after_rate=sum(after[key] for key in keys) / len(keys) if keys else None,
        improved=improved,
        worsened=worsened,
        p_value=mcnemar_exact(improved, worsened) if keys else None,
    )


def _accuracy_outcomes(report: AccuracyReport) -> dict[object, bool]:
    return {(item.fact_key, item.trial): item.correct for item in report.items}


def _adoption_outcomes(report: AdoptionReport) -> dict[object, bool]:
    return {run.trial: run.adopted for run in report.runs}
