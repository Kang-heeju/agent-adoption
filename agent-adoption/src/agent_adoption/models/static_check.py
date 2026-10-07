"""Static check: where, on the way to the agent, product information gets lost."""

from enum import StrEnum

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


class StaticCheckReport(FrozenModel):
    findings: tuple[StaticFinding, ...] = ()
    fact_locations: tuple[FactLocation, ...] = ()  # empty without ground truth
