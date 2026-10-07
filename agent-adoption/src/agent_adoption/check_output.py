"""Human-readable static check report and the per-page summary CSV."""

import csv
from collections import Counter
from pathlib import Path

from agent_adoption.models import (
    ChecklistItem,
    FactCause,
    PageSnapshot,
    Severity,
    StaticCheckReport,
    TextMetrics,
)

_SEVERITY_LABELS = {Severity.CRITICAL: "치명", Severity.WARNING: "경고", Severity.INFO: "참고"}
_SHORT_LABELS = {
    "jsonld_product": "JSON-LD",
    "image_alt": "alt",
    "title": "제목",
    "meta_description": "description",
    "robots_ai": "robots",
    "llms_txt": "llms.txt",
}
_CAUSE_LABELS = {
    FactCause.DELIVERED: "전달",
    FactCause.BLOCKED: "차단",
    FactCause.JS_DEPENDENT: "JS 의존",
    FactCause.LOST_IN_CONVERSION: "변환 손실",
    FactCause.TRUNCATED: "잘림",
    FactCause.IMAGE_ONLY: "이미지",
    FactCause.NOT_FOUND: "못 찾음",
}
SUMMARY_COLUMNS = (
    "url",
    "agent_view",
    "blocked_reason",
    "rendered_chars",
    "raw_chars",
    "raw_ratio",
    "webfetch_chars",
    "truncated",
    "critical",
    "warning",
    "info",
    *_SHORT_LABELS,
    "findings",
)


def describe_report(report: StaticCheckReport) -> list[str]:
    lines = [f"텍스트     : {_describe_metrics(report.metrics)}"]
    for finding in report.findings:
        lines.append(f"[{_SEVERITY_LABELS[finding.severity]}] {finding.code}: {finding.message}")
        if finding.evidence:
            lines.append(f"       근거: {finding.evidence}")
        if finding.recommendation:
            lines.append(f"       처방: {finding.recommendation}")
    lines.append(f"점검표     : {' · '.join(_describe_item(item) for item in report.checklist)}")
    if report.fact_locations:
        causes = Counter(location.cause for location in report.fact_locations)
        counts = " · ".join(f"{_CAUSE_LABELS[cause]} {n}" for cause, n in causes.items())
        lines.append(f"정답 위치  : {len(report.fact_locations)}개 중 {counts}")
    return lines


def summary_row(snapshot: PageSnapshot, report: StaticCheckReport) -> dict[str, str]:
    metrics = report.metrics
    severities = Counter(finding.severity for finding in report.findings)
    checklist = {item.code: _mark(item.passed) for item in report.checklist}
    return {
        "url": snapshot.url,
        "agent_view": "O" if metrics is not None else "X",
        "blocked_reason": "" if metrics is not None else _blocked_reason(snapshot),
        "rendered_chars": _number(metrics.rendered_text_chars if metrics else None),
        "raw_chars": _number(metrics.raw_text_chars if metrics else None),
        "raw_ratio": _raw_ratio(metrics),
        "webfetch_chars": _number(metrics.webfetch_chars if metrics else None),
        "truncated": "O" if snapshot.webfetch and snapshot.webfetch.truncated else "",
        **{severity.value: str(severities[severity]) for severity in Severity},
        **{code: checklist.get(code, "-") for code in _SHORT_LABELS},
        "findings": " ".join(finding.code for finding in report.findings),
    }


def write_summary_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as file:  # BOM: opens in Excel
        writer = csv.DictWriter(file, fieldnames=SUMMARY_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _describe_metrics(metrics: TextMetrics | None) -> str:
    if metrics is None:
        return "에이전트가 받은 페이지 없음"
    rendered = metrics.rendered_text_chars
    parts = [
        f"렌더링 {rendered:,}자" if rendered is not None else None,
        f"원본 HTML {metrics.raw_text_chars:,}자",
        f"변환 {metrics.converted_chars:,}자",
        f"에이전트 {metrics.webfetch_chars:,}자",
    ]
    return " → ".join(part for part in parts if part) + " (공백 제외)"


def _describe_item(item: ChecklistItem) -> str:
    return f"{_SHORT_LABELS.get(item.code, item.code)} {_mark(item.passed)}"


def _mark(passed: bool | None) -> str:
    return "-" if passed is None else ("O" if passed else "X")


def _blocked_reason(snapshot: PageSnapshot) -> str:
    return snapshot.raw.block_reason or snapshot.raw.error or "원본 HTML 없음"


def _raw_ratio(metrics: TextMetrics | None) -> str:
    if metrics is None or not metrics.rendered_text_chars:
        return ""
    return f"{metrics.raw_text_chars / metrics.rendered_text_chars:.2f}"


def _number(value: int | None) -> str:
    return "" if value is None else str(value)
