"""Human-readable improvements and before/after comparisons."""

from agent_adoption.models import Comparison, Improvement, InvarianceReport, PairedTest

_METRIC_LABELS = {"accuracy": "인지 정확도", "adoption": "채택률"}


def describe_improvement(improvement: Improvement) -> list[str]:
    applied, skipped = len(improvement.fixes), len(improvement.skipped)
    lines = [
        f"개선 사본  : 수정 {applied}개 적용 · {skipped}개 건너뜀 · "
        f"web fetch {improvement.webfetch_chars_before:,}자 → "
        f"{improvement.webfetch_chars_after:,}자"
    ]
    lines.extend(f"  + [{fix.fix_type}] {fix.description}" for fix in improvement.fixes)
    lines.extend(f"  - [{skip.fix_type}] {skip.reason}" for skip in improvement.skipped)
    lines.append(f"사실 불변  : {describe_invariance(improvement.invariance)}")
    return lines


def describe_invariance(report: InvarianceReport) -> str:
    if report.passed:
        return "통과"
    found = [
        ("새 숫자", report.added_numbers),
        ("사라진 숫자", report.removed_numbers),
        ("에이전트 대상 지시문", report.injections),
        ("과장 문구", report.hype),
        ("숨긴 텍스트", report.hidden_texts),
        ("바뀐 표기", report.changed_values),
    ]
    return "실패 · " + " · ".join(
        f"{label} {', '.join(values[:5])}" for label, values in found if values
    )


def describe_comparison(comparison: Comparison) -> list[str]:
    return [f"전후 비교  : {describe_test(test)}" for test in comparison.tests]


def describe_test(test: PairedTest) -> str:
    label = _METRIC_LABELS.get(test.metric, test.metric)
    if test.before_rate is None or test.after_rate is None or test.p_value is None:
        return f"{label} 짝지을 결과 없음"
    query = f" '{test.query}'" if test.query else ""
    return (
        f"{label}{query} {test.before_rate:.0%} → {test.after_rate:.0%} "
        f"(쌍 {test.pairs}, 개선 {test.improved}, 악화 {test.worsened}, "
        f"McNemar p={test.p_value:.3g})"
    )
