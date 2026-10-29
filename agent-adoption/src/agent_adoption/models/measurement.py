"""Agent measurements: comprehension accuracy (week 2) and adoption (week 3)."""

from typing import Annotated

from pydantic import Field

from agent_adoption.models.base import FrozenModel
from agent_adoption.models.static_check import FactCause

Probability = Annotated[float, Field(ge=0.0, le=1.0)]


class LlmUsage(FrozenModel):
    model: str
    calls: int = Field(default=1, ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost_usd: float | None = Field(default=None, ge=0.0)  # None: price unknown


class AccuracyItem(FrozenModel):
    fact_key: str
    trial: int = Field(default=0, ge=0)
    question: str
    expected: str
    answered: str | None = None  # None: the agent said the page does not say
    correct: bool
    cause: FactCause | None = None  # where the fact was lost, from the static check


class AccuracyReport(FrozenModel):
    """Answers from the web fetch output only, graded against the ground truth."""

    model: str
    trials: int = Field(ge=0)  # answering runs that produced answers
    items: tuple[AccuracyItem, ...] = ()
    accuracy: Probability | None  # None: nothing to grade (no facts, every run failed)
    usage: LlmUsage | None = None
    errors: tuple[str, ...] = ()  # failed runs, or why no question was asked


class AdoptionTrial(FrozenModel):
    """One shopping run: which results the agent opened and which one it recommended."""

    trial: int = Field(ge=0)
    target_position: int = Field(ge=1)  # where our page sat in the result list
    opened: tuple[str, ...] = ()  # URLs the agent fetched, in order
    recommended_url: str | None = None  # None: recommended nothing
    adopted: bool  # recommended our page
    visited: bool  # opened our page
    reason: str | None = None  # the agent's own explanation of its pick
    calls: int = Field(default=0, ge=0)  # model calls in this run


class AdoptionReport(FrozenModel):
    """Competition against frozen real search results for one query (week 3)."""

    model: str
    query: str
    trials: int = Field(ge=0)  # runs that ended with a recommendation
    selected: int = Field(ge=0)
    visited: int = Field(ge=0)
    adoption_rate: Probability | None  # None: no run finished
    visit_rate: Probability | None
    ci_low: Probability | None = None  # 95% Wilson interval of the adoption rate
    ci_high: Probability | None = None
    runs: tuple[AdoptionTrial, ...] = ()  # the call path of every run, for the report
    usage: LlmUsage | None = None
    errors: tuple[str, ...] = ()


class MeasurementSet(FrozenModel):
    accuracy: AccuracyReport | None = None
    adoption: tuple[AdoptionReport, ...] = ()  # one per search query


class Comparison(FrozenModel):
    before: MeasurementSet
    after: MeasurementSet
    applied_fixes: tuple[str, ...] = ()
    p_value: Probability | None = None
