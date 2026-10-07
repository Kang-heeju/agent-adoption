"""Findings from ground truth: which facts fail to reach the agent, grouped by cause."""

from dataclasses import dataclass

from agent_adoption.checks import recommendations as rec
from agent_adoption.models import (
    FactCause,
    FactLocation,
    GroundTruth,
    Severity,
    Stage,
    StaticFinding,
)


@dataclass(frozen=True)
class _Rule:
    stage: Stage
    severity: Severity
    title: str
    recommendation: str | None


# DELIVERED needs no finding; BLOCKED is already the page-level "blocked" finding.
_RULES = {
    FactCause.JS_DEPENDENT: _Rule(
        Stage.JS_DEPENDENT, Severity.CRITICAL, "JavaScript로만 표시되는 정답 정보", rec.JS_DEPENDENT
    ),
    FactCause.IMAGE_ONLY: _Rule(
        Stage.LOST_IN_CONVERSION, Severity.CRITICAL, "이미지 안에만 있는 정답 정보", rec.IMAGE_ONLY
    ),
    FactCause.LOST_IN_CONVERSION: _Rule(
        Stage.LOST_IN_CONVERSION,
        Severity.CRITICAL,
        "마크다운 변환에서 빠지는 정답 정보",
        rec.CONVERSION_LOSS,
    ),
    FactCause.TRUNCATED: _Rule(
        Stage.TRUNCATED, Severity.CRITICAL, "길이 제한으로 잘리는 정답 정보", rec.TRUNCATED
    ),
    FactCause.NOT_FOUND: _Rule(
        Stage.INTERPRETATION,
        Severity.INFO,
        "어떤 텍스트에서도 찾지 못한 정답 값 (표기가 달라서일 수 있어 정답 검수 필요)",
        None,
    ),
}


def fact_findings(
    locations: tuple[FactLocation, ...], truth: GroundTruth | None
) -> tuple[StaticFinding, ...]:
    if truth is None:
        return ()
    facts = {fact.key: fact for fact in truth.facts}
    findings = []
    for cause, rule in _RULES.items():
        keys = [location.fact_key for location in locations if location.cause is cause]
        if not keys:
            continue
        findings.append(
            StaticFinding(
                code=f"facts_{cause.value}",
                stage=rule.stage,
                severity=rule.severity,
                message=f"{rule.title} {len(keys)}개",
                evidence=", ".join(f"{facts[key].label}({facts[key].value})" for key in keys),
                recommendation=rule.recommendation,
            )
        )
    return tuple(findings)
