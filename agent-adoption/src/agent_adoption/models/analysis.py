"""Full analysis result: the contract between the engine and the web UI.

Only `snapshot` is produced in week 1. The other sections are drafts whose
field details get finalized when each stage is implemented (weeks 2-4); they
exist now so the frontend can be built against a stable shape.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import Field

from agent_adoption.models.base import SCHEMA_VERSION, FrozenModel
from agent_adoption.models.snapshot import PageSnapshot

Probability = Annotated[float, Field(ge=0.0, le=1.0)]


class Stage(StrEnum):
    """Web fetch stage where information gets lost (plan: 1. 정적 검사)."""

    BLOCKED = "blocked"  # ① request refused (403, captcha)
    JS_DEPENDENT = "js_dependent"  # ② only visible after JavaScript runs
    LOST_IN_CONVERSION = "lost_in_conversion"  # ③ image-only text, script-only JSON
    TRUNCATED = "truncated"  # ④ cut by the length limit
    INTERPRETATION = "interpretation"  # ⑤ ambiguous labels (list/sale price...)
    LIGHTHOUSE_LIKE = "lighthouse_like"  # JSON-LD, alt, meta, robots.txt, llms.txt


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class StaticFinding(FrozenModel):
    code: str
    stage: Stage
    severity: Severity
    message: str
    evidence: str | None = None


class StaticCheckReport(FrozenModel):
    findings: tuple[StaticFinding, ...] = ()


class Fact(FrozenModel):
    """One ground-truth item, e.g. key='final_price', value='89000', unit='KRW'."""

    key: str
    label: str
    value: str
    unit: str | None = None
    reviewed: bool = False


class GroundTruth(FrozenModel):
    facts: tuple[Fact, ...] = ()
    extractor_model: str | None = None


class LlmUsage(FrozenModel):
    model: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost_usd: float = Field(ge=0.0)


class AccuracyItem(FrozenModel):
    fact_key: str
    expected: str
    answered: str | None = None
    correct: bool


class AccuracyReport(FrozenModel):
    model: str
    trials: int = Field(ge=0)
    items: tuple[AccuracyItem, ...] = ()
    accuracy: Probability
    usage: LlmUsage | None = None


class AdoptionReport(FrozenModel):
    model: str
    query: str
    trials: int = Field(ge=0)
    selected: int = Field(ge=0)
    visited: int = Field(ge=0)
    adoption_rate: Probability
    visit_rate: Probability
    ci_low: Probability | None = None
    ci_high: Probability | None = None
    usage: LlmUsage | None = None


class MeasurementSet(FrozenModel):
    accuracy: AccuracyReport | None = None
    adoption: AdoptionReport | None = None


class Comparison(FrozenModel):
    before: MeasurementSet
    after: MeasurementSet
    applied_fixes: tuple[str, ...] = ()
    p_value: Probability | None = None


class AnalysisResult(FrozenModel):
    schema_version: str = SCHEMA_VERSION
    run_id: str
    url: str
    created_at: datetime
    snapshot: PageSnapshot
    static_check: StaticCheckReport | None = None
    ground_truth: GroundTruth | None = None
    baseline: MeasurementSet | None = None
    comparison: Comparison | None = None


def analysis_json_schema() -> dict[str, Any]:
    """JSON Schema of `AnalysisResult`, committed under schema/ for the frontend."""
    return AnalysisResult.model_json_schema()
