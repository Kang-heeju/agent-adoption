"""Human-readable ground truth and accuracy results, and the running cost."""

from collections.abc import Iterable

from agent_adoption.models import AccuracyReport, FactCause, GroundTruth, LlmUsage

_CAUSE_LABELS = {
    FactCause.DELIVERED: "전달됨",
    FactCause.BLOCKED: "차단",
    FactCause.JS_DEPENDENT: "JS 의존",
    FactCause.LOST_IN_CONVERSION: "변환 손실",
    FactCause.TRUNCATED: "길이 제한",
    FactCause.IMAGE_ONLY: "이미지 안에만",
    FactCause.NOT_FOUND: "텍스트에서 못 찾음",
}


def describe_truth(truth: GroundTruth) -> list[str]:
    reviewed = sum(fact.reviewed for fact in truth.facts)
    lines = [f"정답       : {len(truth.facts)}개 (검수 {reviewed}개) · {_usage(truth.usage)}"]
    for fact in truth.facts:
        source = " [이미지]" if fact.from_image else ""
        lines.append(f"  - {fact.label}: {fact.value}{source}")
    return lines


def describe_accuracy(report: AccuracyReport) -> list[str]:
    if report.accuracy is None:
        lines = ["인지 정확도: 측정 못 함"]
    else:
        correct = sum(item.correct for item in report.items)
        lines = [
            f"인지 정확도: {report.accuracy:.0%} ({correct}/{len(report.items)}) · "
            f"{report.model} · 시행 {report.trials}회 · {_usage(report.usage)}"
        ]
    for item in report.items:
        mark = "O" if item.correct else "X"
        answered = item.answered if item.answered is not None else "(모름)"
        cause = f" · 원인: {_CAUSE_LABELS[item.cause]}" if item.cause and not item.correct else ""
        lines.append(f"  {mark} {item.question} 정답 {item.expected} / 답 {answered}{cause}")
    lines.extend(f"  오류: {error}" for error in report.errors)
    return lines


def total_cost(usages: Iterable[LlmUsage | None]) -> str:
    known = [usage for usage in usages if usage is not None]
    if not known:
        return "모델 호출 없음"
    cost = sum(usage.cost_usd or 0.0 for usage in known)
    unpriced = sum(usage.cost_usd is None for usage in known)
    note = f" (가격 미등록 모델 {unpriced}건 제외)" if unpriced else ""
    return f"${cost:.4f}, 호출 {sum(usage.calls for usage in known)}회{note}"


def _usage(usage: LlmUsage | None) -> str:
    if usage is None:
        return "모델 호출 없음"
    cost = f"${usage.cost_usd:.4f}" if usage.cost_usd is not None else "가격 미등록"
    return f"토큰 {usage.input_tokens:,}+{usage.output_tokens:,} · {cost}"
