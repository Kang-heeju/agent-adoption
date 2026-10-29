"""Fix templates: from the static check's findings to edits of the raw HTML.

Every fix restates what a person already sees on the page, verbatim from the
reviewed ground truth; nothing is invented (plan rule 1, checked afterwards by
`invariance`). Each fact's cause picks the fix:

JS_DEPENDENT, LOST_IN_CONVERSION, reviewed IMAGE_ONLY -> TEXT_FOR_HIDDEN
TRUNCATED                                             -> FRONT_LOAD
NOT_FOUND facts are never restated: the value is in no text of this snapshot, so
it may be outdated (a changed price) or spelled differently. Image-only values
need a person's review: a model's reading of a screenshot is not proof.
both go into one "상품 핵심 정보" table at the top of <body>, so the agent reads
them before any length limit. JSON-LD and meta description are added only when
missing. A page the agent never received (blocked) cannot be fixed by editing
it: that is server configuration.
"""

import re
from collections.abc import Collection
from dataclasses import dataclass

from agent_adoption.checks.html_signals import meta_description, product_jsonld
from agent_adoption.improve.html_edit import (
    insert_at_body_start,
    insert_in_head,
    jsonld_script,
    meta_description_tag,
    summary_section,
)
from agent_adoption.models import Fact, FactCategory, FactCause, GroundTruth, StaticCheckReport
from agent_adoption.models.improve import AppliedFix, FixType, SkippedFix

_TEXT_CAUSES = frozenset({FactCause.JS_DEPENDENT, FactCause.LOST_IN_CONVERSION})
_DIGITS = re.compile(r"\d")
_META_CHARS = 160
NOT_RECEIVED = "에이전트가 페이지를 받지 못함(차단·오류): 서버 설정 문제라 사본 수정으로 못 고침"


@dataclass(frozen=True)
class FixResult:
    html: str
    applied: tuple[AppliedFix, ...]
    skipped: tuple[SkippedFix, ...]


def apply_fixes(
    raw_html: str,
    report: StaticCheckReport,
    truth: GroundTruth,
    *,
    wanted: Collection[FixType] = tuple(FixType),
    summary: str | None = None,
) -> FixResult:
    """Edit `raw_html` with the wanted fixes. `summary` is a pre-checked LLM sentence."""
    if report.metrics is None:  # the agent got no page
        blocked = tuple(SkippedFix(fix_type=fix, reason=NOT_RECEIVED) for fix in wanted)
        return FixResult(html=raw_html, applied=(), skipped=blocked)
    causes = {location.fact_key: location.cause for location in report.fact_locations}
    applied: list[AppliedFix] = []
    skipped: list[SkippedFix] = []
    rows: list[Fact] = []
    for fix_type, keys in _fact_fixes(truth, causes, wanted):
        if not keys:
            skipped.append(SkippedFix(fix_type=fix_type, reason="해당하는 정답 항목이 없습니다."))
            continue
        rows.extend(fact for fact in truth.facts if fact.key in keys and fact not in rows)
        applied.append(_fact_fix(fix_type, truth, keys))
    html = raw_html
    use_summary = FixType.LLM_SUMMARY in wanted and summary is not None
    if rows or use_summary:
        section = summary_section(
            [(fact.label, fact.value) for fact in rows], summary if use_summary else None
        )
        html = insert_at_body_start(html, section)
    if use_summary and summary is not None:
        applied.append(
            AppliedFix(
                fix_type=FixType.LLM_SUMMARY,
                description="정답 항목만으로 쓴 상품 소개 문장을 핵심 정보 위에 넣었습니다.",
                inserted_chars=len(summary),
            )
        )
    for fix_type in (FixType.PRODUCT_JSONLD, FixType.META_DESCRIPTION):
        if fix_type in wanted:
            html, outcome = _head_fix(fix_type, html, raw_html, truth)
            if isinstance(outcome, AppliedFix):
                applied.append(outcome)
            else:
                skipped.append(outcome)
    return FixResult(html=html, applied=tuple(applied), skipped=tuple(skipped))


def _fact_fixes(
    truth: GroundTruth, causes: dict[str, FactCause], wanted: Collection[FixType]
) -> list[tuple[FixType, tuple[str, ...]]]:
    hidden = tuple(
        fact.key
        for fact in truth.facts
        if causes.get(fact.key) in _TEXT_CAUSES
        or (causes.get(fact.key) is FactCause.IMAGE_ONLY and fact.reviewed)
    )
    truncated = tuple(
        fact.key for fact in truth.facts if causes.get(fact.key) is FactCause.TRUNCATED
    )
    candidates = ((FixType.TEXT_FOR_HIDDEN, hidden), (FixType.FRONT_LOAD, truncated))
    return [(fix_type, keys) for fix_type, keys in candidates if fix_type in wanted]


def _fact_fix(fix_type: FixType, truth: GroundTruth, keys: tuple[str, ...]) -> AppliedFix:
    labels = ", ".join(fact.label for fact in truth.facts if fact.key in keys)
    description = {
        FixType.TEXT_FOR_HIDDEN: f"JS·이미지에만 있던 정보를 원본 HTML 맨 앞 텍스트 표로: {labels}",
        FixType.FRONT_LOAD: f"길이 제한에 잘리던 정보를 맨 앞 텍스트 표로: {labels}",
    }[fix_type]
    inserted = sum(len(fact.label) + len(fact.value) for fact in truth.facts if fact.key in keys)
    return AppliedFix(
        fix_type=fix_type, description=description, fact_keys=keys, inserted_chars=inserted
    )


def _head_fix(
    fix_type: FixType, html: str, original: str, truth: GroundTruth
) -> tuple[str, AppliedFix | SkippedFix]:
    if fix_type is FixType.PRODUCT_JSONLD:
        if product_jsonld(original).complete:
            return html, SkippedFix(fix_type=fix_type, reason="상품 JSON-LD가 이미 있습니다.")
        data = product_jsonld_data(truth)
        if data is None:
            return html, SkippedFix(fix_type=fix_type, reason="상품명이나 원화 판매가가 없습니다.")
        fragment = jsonld_script(data)
        description = "schema.org Product JSON-LD(상품명, 판매가)를 원본 HTML에 넣었습니다."
    else:
        if meta_description(original):
            return html, SkippedFix(fix_type=fix_type, reason="meta description이 이미 있습니다.")
        content = meta_content(truth)
        if not content:
            return html, SkippedFix(fix_type=fix_type, reason="요약에 쓸 정답 항목이 없습니다.")
        fragment = meta_description_tag(content)
        description = f"meta description을 넣었습니다: {content}"
    return insert_in_head(html, fragment), AppliedFix(
        fix_type=fix_type, description=description, inserted_chars=len(fragment)
    )


def product_jsonld_data(truth: GroundTruth) -> dict[str, object] | None:
    name = _first(truth, FactCategory.NAME)
    price = _sale_price(truth)
    if name is None or price is None:
        return None
    amount = re.sub(r"[^\d]", "", price.value)
    if not amount or not ("원" in price.value or "₩" in price.value):
        return None
    return {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": name.value,
        "offers": {"@type": "Offer", "price": amount, "priceCurrency": "KRW"},
    }


def meta_content(truth: GroundTruth) -> str:
    picks = [
        _first(truth, FactCategory.NAME),
        _sale_price(truth),
        _first(truth, FactCategory.SHIPPING),
    ]
    specs = [fact for fact in truth.facts if fact.category is FactCategory.SPEC][:2]
    parts = [picks[0].value] if picks[0] else []
    parts.extend(f"{fact.label} {fact.value}" for fact in (*picks[1:], *specs) if fact)
    return " · ".join(parts)[:_META_CHARS]


def _sale_price(truth: GroundTruth) -> Fact | None:
    prices = [
        fact
        for fact in truth.facts
        if fact.category is FactCategory.PRICE and _DIGITS.search(fact.value)
    ]
    sale = [fact for fact in prices if "sale" in fact.key or "판매" in fact.label]
    return next(iter(sale or prices), None)


def _first(truth: GroundTruth, category: FactCategory) -> Fact | None:
    return next((fact for fact in truth.facts if fact.category is category), None)
