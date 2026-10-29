import re
from pathlib import Path
from typing import Any

import pytest

from agent_adoption.compete.arena import build_arena
from agent_adoption.config import CompeteConfig, MeasureConfig
from agent_adoption.improve.apply import improve_snapshot, improved_dir, load_improvement
from agent_adoption.improve.compare import compare_snapshot, paired_test
from agent_adoption.measure.llm import LlmRequest, TextPart
from agent_adoption.models import FixType, SearchQuery
from agent_adoption.store import save_model

from ..compete.helpers import FakeCollect, FakeSearch, hit
from ..measure.fakes import FakeLlm
from ..pages import URL, PageBuilder
from .test_apply import SHORT
from .test_fixes import RAW, RENDERED, TRUTH

SUMMARY = "상품 핵심 정보"


def reader(request: LlmRequest) -> dict[str, Any]:
    """Answers what the page shows; recommends our page only once it shows the summary."""
    prompt = "".join(part.text for part in request.parts if isinstance(part, TextPart))
    properties = request.schema["properties"]
    if "answers" in properties:  # type: ignore[operator]
        page = prompt.split("질문 (key: 질문):")[0]
        ids = re.findall(r"- (q\d+):", prompt)
        values = {fact.key: fact.value for fact in TRUTH.facts}
        keys = [fact.key for fact in TRUTH.facts]
        return {
            "answers": [
                {"key": qid, "answer": values[key] if values[key] in page else None}
                for qid, key in zip(ids, keys, strict=True)
            ]
        }
    if "열어 본 페이지" not in prompt:
        return {"action": "fetch", "fetch": ["r1", "r2"], "recommend": None, "reason": ""}
    ours = re.search(r"\[(r\d)\] 두유", prompt)
    ours_id = ours.group(1) if ours else "r1"
    rival_id = "r2" if ours_id == "r1" else "r1"
    pick = ours_id if SUMMARY in prompt else rival_id
    return {"action": "recommend", "fetch": [], "recommend": pick, "reason": "조건에 맞음"}


@pytest.fixture
async def setup(pages: PageBuilder, tmp_path: Path) -> tuple[Path, Any, Path]:
    directory, snapshot = pages.build(RAW, RENDERED, config=SHORT)
    arenas = tmp_path / "arenas"
    await build_arena(
        URL,
        SearchQuery(text="두유 추천해줘", search_terms="두유"),
        arenas,
        search=FakeSearch((hit(1, "https://rival.example.com/p"),)),
        config=CompeteConfig(results=1),
        collect=FakeCollect(pages),
    )
    await improve_snapshot(
        directory, snapshot, TRUTH, wanted=(FixType.TEXT_FOR_HIDDEN, FixType.FRONT_LOAD)
    )
    return directory, snapshot, arenas


async def test_remeasures_the_copy_under_the_same_conditions(
    setup: tuple[Path, Any, Path],
) -> None:
    directory, snapshot, arenas = setup
    comparison = await compare_snapshot(
        directory,
        snapshot,
        TRUTH,
        FakeLlm(reader),
        arenas_root=arenas,
        measure=MeasureConfig(trials=2),
        compete=CompeteConfig(trials=2),
    )
    accuracy, adoption = comparison.tests
    assert accuracy.metric == "accuracy" and accuracy.pairs == 2 * len(TRUTH.facts)
    assert accuracy.after_rate is not None and accuracy.before_rate is not None
    assert accuracy.after_rate > accuracy.before_rate and accuracy.worsened == 0
    assert adoption.metric == "adoption" and adoption.query == "두유 추천해줘"
    assert (adoption.before_rate, adoption.after_rate) == (0.0, 1.0)
    before_runs = comparison.before.adoption[0].runs
    after_runs = comparison.after.adoption[0].runs
    assert [r.target_position for r in before_runs] == [r.target_position for r in after_runs]
    assert comparison.improvement.variant == "all"


async def test_without_arenas_only_accuracy_is_compared(setup: tuple[Path, Any, Path]) -> None:
    directory, snapshot, _ = setup
    comparison = await compare_snapshot(
        directory,
        snapshot,
        TRUTH,
        FakeLlm(reader),
        arenas_root=None,
        measure=MeasureConfig(),
        compete=CompeteConfig(),
    )
    assert [test.metric for test in comparison.tests] == ["accuracy"]


async def test_refuses_copies_that_failed_invariance_or_changed_nothing(
    setup: tuple[Path, Any, Path], pages: PageBuilder
) -> None:
    directory, snapshot, arenas = setup
    target, improvement = load_improvement(directory)
    broken = improvement.updated(invariance=improvement.invariance.updated(passed=False))
    save_model(target, "improvement.json", broken)
    with pytest.raises(ValueError, match="사실 불변"):
        await compare_snapshot(
            directory,
            snapshot,
            TRUTH,
            FakeLlm(reader),
            arenas_root=arenas,
            measure=MeasureConfig(),
            compete=CompeteConfig(),
        )
    save_model(target, "improvement.json", improvement.updated(fixes=()))
    with pytest.raises(ValueError, match="적용된 수정"):
        await compare_snapshot(
            directory,
            snapshot,
            TRUTH,
            FakeLlm(reader),
            arenas_root=arenas,
            measure=MeasureConfig(),
            compete=CompeteConfig(),
        )
    other, other_snapshot = pages.build(RAW, RENDERED)
    assert not improved_dir(other).exists()
    with pytest.raises(FileNotFoundError):
        await compare_snapshot(
            other,
            other_snapshot,
            TRUTH,
            FakeLlm(reader),
            arenas_root=None,
            measure=MeasureConfig(),
            compete=CompeteConfig(),
        )


def test_paired_test_counts_flips_on_shared_keys_only() -> None:
    before = {1: False, 2: False, 3: True, 4: True}
    after = {1: True, 2: True, 3: True, 5: False}
    test = paired_test("adoption", before, after, query="q")
    assert (test.pairs, test.improved, test.worsened) == (3, 2, 0)
    assert test.before_rate == pytest.approx(1 / 3) and test.after_rate == 1.0
    assert test.p_value == 0.5
    empty = paired_test("accuracy", {}, {})
    assert empty.pairs == 0 and empty.p_value is None and empty.before_rate is None
