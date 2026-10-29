"""Result data models. `AnalysisResult` is the contract shared with the web UI."""

from agent_adoption.models.analysis import AnalysisResult, analysis_json_schema
from agent_adoption.models.base import SCHEMA_VERSION, FrozenModel
from agent_adoption.models.compete import Arena, ArenaPage, QuerySet, SearchHit, SearchQuery
from agent_adoption.models.improve import (
    AppliedFix,
    Comparison,
    EffectsReport,
    FixEffect,
    FixType,
    Improvement,
    InvarianceReport,
    PairedTest,
    SkippedFix,
)
from agent_adoption.models.measurement import (
    AccuracyItem,
    AccuracyReport,
    AdoptionReport,
    AdoptionTrial,
    LlmUsage,
    MeasurementSet,
    Probability,
)
from agent_adoption.models.snapshot import (
    ExtractionMode,
    PageSnapshot,
    RawFetchResult,
    RenderResult,
    SiteFile,
    WebFetchView,
)
from agent_adoption.models.static_check import (
    ChecklistItem,
    FactCause,
    FactLocation,
    Severity,
    Stage,
    StaticCheckReport,
    StaticFinding,
    TextMetrics,
)
from agent_adoption.models.truth import Fact, FactCategory, GroundTruth

__all__ = [
    "SCHEMA_VERSION",
    "AccuracyItem",
    "AccuracyReport",
    "AdoptionReport",
    "AdoptionTrial",
    "AnalysisResult",
    "AppliedFix",
    "Arena",
    "ArenaPage",
    "ChecklistItem",
    "Comparison",
    "EffectsReport",
    "ExtractionMode",
    "Fact",
    "FactCategory",
    "FactCause",
    "FactLocation",
    "FixEffect",
    "FixType",
    "FrozenModel",
    "GroundTruth",
    "Improvement",
    "InvarianceReport",
    "LlmUsage",
    "MeasurementSet",
    "PageSnapshot",
    "PairedTest",
    "Probability",
    "QuerySet",
    "RawFetchResult",
    "RenderResult",
    "SearchHit",
    "SearchQuery",
    "Severity",
    "SiteFile",
    "SkippedFix",
    "Stage",
    "StaticCheckReport",
    "StaticFinding",
    "TextMetrics",
    "WebFetchView",
    "analysis_json_schema",
]
