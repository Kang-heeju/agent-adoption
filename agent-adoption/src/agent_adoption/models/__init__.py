"""Result data models. `AnalysisResult` is the contract shared with the web UI."""

from agent_adoption.models.analysis import (
    AccuracyItem,
    AccuracyReport,
    AdoptionReport,
    AnalysisResult,
    Comparison,
    Fact,
    GroundTruth,
    LlmUsage,
    MeasurementSet,
    Severity,
    Stage,
    StaticCheckReport,
    StaticFinding,
    analysis_json_schema,
)
from agent_adoption.models.base import SCHEMA_VERSION, FrozenModel
from agent_adoption.models.snapshot import (
    ExtractionMode,
    PageSnapshot,
    RawFetchResult,
    RenderResult,
    WebFetchView,
)

__all__ = [
    "SCHEMA_VERSION",
    "AccuracyItem",
    "AccuracyReport",
    "AdoptionReport",
    "AnalysisResult",
    "Comparison",
    "ExtractionMode",
    "Fact",
    "FrozenModel",
    "GroundTruth",
    "LlmUsage",
    "MeasurementSet",
    "PageSnapshot",
    "RawFetchResult",
    "RenderResult",
    "Severity",
    "Stage",
    "StaticCheckReport",
    "StaticFinding",
    "WebFetchView",
    "analysis_json_schema",
]
