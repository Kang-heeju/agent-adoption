from agent_adoption.config import MeasureConfig
from agent_adoption.improve.effects import fix_effects
from agent_adoption.models import FixType

from ..measure.fakes import FakeLlm
from ..pages import PageBuilder
from .test_apply import SHORT
from .test_compare import reader
from .test_fixes import RAW, RENDERED, TRUTH


async def test_each_fix_type_alone_against_one_baseline(pages: PageBuilder) -> None:
    directory, snapshot = pages.build(RAW, RENDERED, config=SHORT)
    llm = FakeLlm(reader)
    report = await fix_effects(directory, snapshot, TRUTH, llm, MeasureConfig(trials=1))
    by_type = {effect.fix_type: effect for effect in report.effects}

    hidden = by_type[FixType.TEXT_FOR_HIDDEN]
    assert hidden.applied and hidden.accuracy is not None and hidden.accuracy.improved > 0
    front = by_type[FixType.FRONT_LOAD].accuracy
    assert front is not None and front.improved == 1  # volume, cut by the limit
    assert by_type[FixType.PRODUCT_JSONLD].applied  # the page had no JSON-LD
    jsonld = by_type[FixType.PRODUCT_JSONLD].accuracy
    assert jsonld is not None and jsonld.improved == 0  # scripts never reach web fetch
    summary = by_type[FixType.LLM_SUMMARY]
    assert not summary.applied and summary.note  # the reader returns no summary field
    assert (directory / "improved" / "front_load" / "webfetch.md").is_file()
    assert report.trials == 1 and len(report.effects) == len(FixType)
    applied = sum(effect.applied for effect in report.effects)
    assert report.usage is not None and report.usage.calls == 1 + applied


async def test_a_copy_failing_invariance_is_not_measured(pages: PageBuilder) -> None:
    directory, snapshot = pages.build(RAW, RENDERED, config=SHORT)
    llm = FakeLlm(lambda request: {"summary": "역대급 최저가 두유", "answers": []})
    report = await fix_effects(
        directory, snapshot, TRUTH, llm, MeasureConfig(), fix_types=(FixType.LLM_SUMMARY,)
    )
    assert not report.effects[0].applied and report.effects[0].accuracy is None
