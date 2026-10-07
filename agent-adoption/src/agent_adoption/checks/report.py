"""Static check v0 for one collected page: findings, checklist, metrics, fact causes."""

from pathlib import Path

from agent_adoption.checks.checklist import run_checklist
from agent_adoption.checks.delivery import delivery_findings, text_metrics
from agent_adoption.checks.fact_findings import fact_findings
from agent_adoption.checks.fact_locator import locate_facts
from agent_adoption.checks.page_texts import load_page_texts
from agent_adoption.models import GroundTruth, PageSnapshot, Severity, StaticCheckReport

_SEVERITY_RANK = {Severity.CRITICAL: 0, Severity.WARNING: 1, Severity.INFO: 2}


def run_static_check(
    directory: Path, snapshot: PageSnapshot, truth: GroundTruth | None = None
) -> StaticCheckReport:
    """Check the snapshot in `directory`. Without ground truth, fact causes are skipped."""
    if truth is not None and truth.url != snapshot.url:
        raise ValueError(f"정답 URL({truth.url})이 스냅샷 URL({snapshot.url})과 다릅니다.")
    texts = load_page_texts(directory, snapshot)
    metrics = text_metrics(texts)
    locations = locate_facts(texts, truth) if truth is not None else ()
    checklist = run_checklist(texts, snapshot)
    findings = (
        *delivery_findings(snapshot, texts, metrics),
        *fact_findings(locations, truth),
        *(outcome.finding for outcome in checklist if outcome.finding is not None),
    )
    return StaticCheckReport(
        findings=tuple(sorted(findings, key=lambda finding: _SEVERITY_RANK[finding.severity])),
        checklist=tuple(outcome.item for outcome in checklist),
        metrics=metrics,
        fact_locations=locations,
    )
