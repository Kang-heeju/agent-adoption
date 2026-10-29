"""Full analysis result: the contract between the engine and the web UI.

Week 1 produced `snapshot`; week 2 added the static check, ground truth and
comprehension accuracy; week 3 adoption (in `baseline`); week 4 the improved
copy and the paired before/after comparison.
"""

from datetime import datetime
from typing import Any

from agent_adoption.models.base import SCHEMA_VERSION, FrozenModel
from agent_adoption.models.improve import Comparison
from agent_adoption.models.measurement import MeasurementSet
from agent_adoption.models.snapshot import PageSnapshot
from agent_adoption.models.static_check import StaticCheckReport
from agent_adoption.models.truth import GroundTruth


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
    errors: tuple[str, ...] = ()  # steps that failed; the others still ran


def analysis_json_schema() -> dict[str, Any]:
    """JSON Schema of `AnalysisResult`, committed under schema/ for the frontend."""
    return AnalysisResult.model_json_schema()
