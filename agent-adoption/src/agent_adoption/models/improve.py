"""Improvements (week 4): fixes applied to a copy of the page, the fact invariance
check, and the paired before/after tests."""

from enum import StrEnum

from pydantic import Field

from agent_adoption.models.base import FrozenModel
from agent_adoption.models.measurement import LlmUsage, MeasurementSet, Probability


class FixType(StrEnum):
    """One kind of presentation fix, chosen from static check results."""

    TEXT_FOR_HIDDEN = "text_for_hidden"  # JS-only / image-only / dropped facts as a text table
    FRONT_LOAD = "front_load"  # facts cut by the length limit, repeated at the top
    LLM_SUMMARY = "llm_summary"  # a model-written summary sentence from the facts only
    PRODUCT_JSONLD = "product_jsonld"  # schema.org Product in the raw HTML
    META_DESCRIPTION = "meta_description"  # search snippet when the page has none


class AppliedFix(FrozenModel):
    fix_type: FixType
    description: str
    fact_keys: tuple[str, ...] = ()  # facts the fix carries
    inserted_chars: int = Field(default=0, ge=0)


class SkippedFix(FrozenModel):
    fix_type: FixType
    reason: str


class InvarianceReport(FrozenModel):
    """Did the edit keep every fact? Any finding fails the improved copy."""

    passed: bool
    added_numbers: tuple[str, ...] = ()  # in the improved text, nowhere on the original page
    removed_numbers: tuple[str, ...] = ()  # on the original page, gone after the edit
    injections: tuple[str, ...] = ()  # added text that addresses AI agents
    hype: tuple[str, ...] = ()  # superlatives the original did not use
    hidden_texts: tuple[str, ...] = ()  # text added inside hidden elements
    changed_values: tuple[str, ...] = ()  # facts quoted only in part (LLM summary check)


class Improvement(FrozenModel):
    """An improved copy of one snapshot (raw HTML edited, web fetch view rebuilt)."""

    url: str
    source_snapshot: str  # snapshot_id of the original
    variant: str  # "all", or one fix type for per-type effects
    fixes: tuple[AppliedFix, ...] = ()
    skipped: tuple[SkippedFix, ...] = ()
    invariance: InvarianceReport
    webfetch_chars_before: int = Field(ge=0)
    webfetch_chars_after: int = Field(ge=0)
    usage: LlmUsage | None = None  # the LLM summary, when one was written


class PairedTest(FrozenModel):
    """Before/after on the same items and trials: exact McNemar test on the flips."""

    metric: str  # "accuracy" or "adoption"
    query: str | None = None  # adoption: which search query
    pairs: int = Field(ge=0)
    before_rate: Probability | None
    after_rate: Probability | None
    improved: int = Field(ge=0)  # wrong/not adopted before, right/adopted after
    worsened: int = Field(ge=0)
    p_value: Probability | None  # None: no pairs


class Comparison(FrozenModel):
    """The same measurements on the original and the improved copy, paired."""

    before: MeasurementSet
    after: MeasurementSet
    improvement: Improvement
    tests: tuple[PairedTest, ...] = ()  # accuracy, then one per adoption query


class FixEffect(FrozenModel):
    """One fix type applied alone, measured against the original by accuracy."""

    fix_type: FixType
    applied: bool  # False: nothing to fix of this kind, or the copy failed a check
    note: str | None = None  # why it was not applied or not measured
    accuracy: PairedTest | None = None


class EffectsReport(FrozenModel):
    """Per-fix-type effects on one page (plan: 수정 유형별 효과, by the cheap metric)."""

    url: str
    model: str
    trials: int = Field(ge=1)
    effects: tuple[FixEffect, ...] = ()
    usage: LlmUsage | None = None  # every answering run, before and after
