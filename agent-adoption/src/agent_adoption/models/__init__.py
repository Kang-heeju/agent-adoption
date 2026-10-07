"""Result data models. `AnalysisResult` is the contract shared with the web UI."""

from agent_adoption.models.analysis import AnalysisResult, analysis_json_schema
from agent_adoption.models.base import SCHEMA_VERSION, FrozenModel
from agent_adoption.models.measurement import (
    AccuracyItem,
    AccuracyReport,
    AdoptionReport,
    Comparison,
    LlmUsage,
    MeasurementSet,
    Probability,
)
from agent_adoption.models.snapshot import (
    ExtractionMode,
    PageSnapshot,
    RawFetchResult,
    RenderResult,
    WebFetchView,
)
from agent_adoption.models.static_check import (
    FactCause,
    FactLocation,
    Severity,
    Stage,
    StaticCheckReport,
    StaticFinding,
)
from agent_adoption.models.truth import Fact, FactCategory, GroundTruth

__all__ = [
    "SCHEMA_VERSION",
    "AccuracyItem",
    "AccuracyReport",
    "AdoptionReport",
    "AnalysisResult",
    "Comparison",
    "ExtractionMode",
    "Fact",
    "FactCategory",
    "FactCause",
    "FactLocation",
    "FrozenModel",
    "GroundTruth",
    "LlmUsage",
    "MeasurementSet",
    "PageSnapshot",
    "Probability",
    "RawFetchResult",
    "RenderResult",
    "Severity",
    "Stage",
    "StaticCheckReport",
    "StaticFinding",
    "WebFetchView",
    "analysis_json_schema",
]
