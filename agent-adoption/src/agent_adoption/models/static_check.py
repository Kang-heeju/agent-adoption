"""Static check: where, on the way to the agent, product information gets lost."""

from enum import StrEnum

from pydantic import Field

from agent_adoption.models.base import FrozenModel


class Stage(StrEnum):
    """Web fetch stage where information gets lost (plan: 1. 정적 검사)."""

    BLOCKED = "blocked"  # ① request refused (403, captcha)
    JS_DEPENDENT = "js_dependent"  # ② only visible after JavaScript runs
    LOST_IN_CONVERSION = "lost_in_conversion"  # ③ dropped by extraction, image-only text
    TRUNCATED = "truncated"  # ④ cut by the length limit
    INTERPRETATION = "interpretation"  # ⑤ ambiguous labels (list/sale price...)
    LIGHTHOUSE_LIKE = "lighthouse_like"  # JSON-LD, alt, meta, robots.txt, llms.txt


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class FactCause(StrEnum):
    """Why one ground-truth fact does or does not reach the agent (plan: 원인 분류)."""

    DELIVERED = "delivered"  # in the web fetch output
    BLOCKED = "blocked"  # the agent got no page at all
    JS_DEPENDENT = "js_dependent"  # rendered text only: loaded by JavaScript
    LOST_IN_CONVERSION = "lost_in_conversion"  # in the raw HTML text, dropped by extraction
    TRUNCATED = "truncated"  # converted, but after the length limit
    IMAGE_ONLY = "image_only"  # in no text; the extractor saw it in the screenshot
    NOT_FOUND = "not_found"  # in no text, and not marked as image-only: check the value


class StaticFinding(FrozenModel):
    code: str
    stage: Stage
    severity: Severity
    message: str
    evidence: str | None = None
    recommendation: str | None = None


class FactLocation(FrozenModel):
    """Where one fact's value can be found along the way to the agent."""

    fact_key: str
    in_webfetch: bool
    in_full_conversion: bool  # converted text before the length limit
    in_raw_text: bool  # visible text of the raw HTML, no JavaScript
    in_raw_source: bool  # anywhere in the raw HTML, <script> data included
    in_rendered_text: bool
    cause: FactCause


class ChecklistItem(FrozenModel):
    """One Lighthouse-like check, judged on what the agent receives (the raw HTML)."""

    code: str
    label: str
    passed: bool | None  # None: could not be checked (no raw page, file not collected)
    detail: str | None = None


class TextMetrics(FrozenModel):
    """How much text survives each step on the way to the agent (characters)."""

    rendered_text_chars: int | None = Field(default=None, ge=0)  # None: no render
    raw_text_chars: int = Field(ge=0)  # visible without JavaScript
    converted_chars: int = Field(ge=0)  # after conversion, before the length limit
    webfetch_chars: int = Field(ge=0)  # what the agent finally reads


class StaticCheckReport(FrozenModel):
    findings: tuple[StaticFinding, ...] = ()
    checklist: tuple[ChecklistItem, ...] = ()
    metrics: TextMetrics | None = None  # None: the agent got no page
    fact_locations: tuple[FactLocation, ...] = ()  # empty without ground truth
