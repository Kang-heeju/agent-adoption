"""Why an improved copy changed nothing, in words a report reader can follow."""

from agent_adoption.models.improve import FixType, InvarianceReport, SkippedFix

# Same names as the screen (frontend/src/lib/labels.ts).
FIX_LABELS: dict[FixType, str] = {
    FixType.TEXT_FOR_HIDDEN: "숨은 정보를 텍스트로",
    FixType.FRONT_LOAD: "핵심 정보를 앞으로",
    FixType.LLM_SUMMARY: "상품 요약 문장",
    FixType.PRODUCT_JSONLD: "Product JSON-LD",
    FixType.META_DESCRIPTION: "meta description",
}

_FINDINGS = (
    ("added_numbers", "원본에 없는 숫자"),
    ("removed_numbers", "사라진 숫자"),
    ("injections", "에이전트에게 건네는 문구"),
    ("hype", "원본에 없는 과장 표현"),
    ("hidden_texts", "숨긴 요소에 넣은 글"),
    ("changed_values", "일부만 옮긴 값"),
)


def describe_findings(report: InvarianceReport) -> str:
    """What a failed fact check found, e.g. '원본에 없는 숫자 9,900'."""
    parts = [
        f"{label} {', '.join(found)}"
        for name, label in _FINDINGS
        if (found := getattr(report, name))
    ]
    return "; ".join(parts)


def no_fix_message(skipped: tuple[SkippedFix, ...]) -> str:
    """For the report when no fix applied: each reason once, with the fixes it stopped.

    Several reasons come one per line after the first; the screen shows them as a list.
    """
    head = "적용할 수 있는 수정이 없어 재측정하지 않았습니다"
    by_reason: dict[str, list[str]] = {}
    for skip in skipped:
        by_reason.setdefault(skip.reason, []).append(FIX_LABELS[skip.fix_type])
    if not by_reason:
        return f"{head}."
    if len(by_reason) == 1:
        return f"{head}: {next(iter(by_reason))}"
    lines = [f"{', '.join(names)}: {reason}" for reason, names in by_reason.items()]
    return "\n".join([f"{head}:", *lines])
