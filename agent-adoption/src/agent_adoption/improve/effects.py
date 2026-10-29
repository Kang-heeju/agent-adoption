"""Which kind of fix helps? Each fix type alone on its own copy, by accuracy.

The original is measured once; each fix type gets a copy with only that fix
(`<snapshot>/improved/<fix type>/`) and the same questions and trial count, so
every comparison shares one baseline. Accuracy is the cheap metric the plan
uses for this; adoption is measured only for the combined copy.
"""

from collections.abc import Sequence
from pathlib import Path

from agent_adoption.config import ImproveConfig, MeasureConfig
from agent_adoption.improve.apply import improve_snapshot
from agent_adoption.improve.compare import paired_test
from agent_adoption.measure.accuracy import measure_accuracy
from agent_adoption.measure.llm import LlmClient
from agent_adoption.measure.usage import total_usage
from agent_adoption.models import AccuracyReport, FixType, GroundTruth, LlmUsage, PageSnapshot
from agent_adoption.models.improve import EffectsReport, FixEffect
from agent_adoption.store import load_snapshot


async def fix_effects(
    directory: Path,
    snapshot: PageSnapshot,
    truth: GroundTruth,
    llm: LlmClient,
    measure: MeasureConfig,
    *,
    fix_types: Sequence[FixType] = tuple(FixType),
    improve: ImproveConfig | None = None,
) -> EffectsReport:
    before = await measure_accuracy(directory, snapshot, truth, llm, measure)
    usages = [before.usage]
    effects = []
    for fix_type in fix_types:
        effect, used = await _one(
            directory, snapshot, truth, llm, measure, fix_type, before, improve
        )
        effects.append(effect)
        usages.extend(used)
    return EffectsReport(
        url=snapshot.url,
        model=measure.answer_model,
        trials=measure.trials,
        effects=tuple(effects),
        usage=total_usage([usage for usage in usages if usage is not None]),
    )


async def _one(
    directory: Path,
    snapshot: PageSnapshot,
    truth: GroundTruth,
    llm: LlmClient,
    measure: MeasureConfig,
    fix_type: FixType,
    before: AccuracyReport,
    improve: ImproveConfig | None,
) -> tuple[FixEffect, list[LlmUsage | None]]:
    target, improvement = await improve_snapshot(
        directory,
        snapshot,
        truth,
        wanted=(fix_type,),
        llm=llm,
        config=improve,
        variant=fix_type.value,
    )
    if not improvement.fixes:
        reasons = "; ".join(skip.reason for skip in improvement.skipped) or "적용할 것이 없음"
        return FixEffect(fix_type=fix_type, applied=False, note=reasons), []
    if not improvement.invariance.passed:
        note = "사실 불변 검사 실패"
        return FixEffect(fix_type=fix_type, applied=False, note=note), []
    after = await measure_accuracy(target, load_snapshot(target), truth, llm, measure)
    test = paired_test("accuracy", _outcomes(before), _outcomes(after))
    return FixEffect(fix_type=fix_type, applied=True, accuracy=test), [after.usage]


def _outcomes(report: AccuracyReport) -> dict[object, bool]:
    return {(item.fact_key, item.trial): item.correct for item in report.items}
