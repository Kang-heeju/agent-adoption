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
_BACKED_CAUSES = _TEXT_CAUSES | {FactCause.DELIVERED, FactCause.TRUNCATED}
_KOREAN_UNIT = re.compile(r"\d\s*[만억천]")
_WON_AMOUNT = re.compile(r"(?:₩\s*)?(\d{1,3}(?:,\d{3})+|\d+)\s*원?")
_DIGITS = re.compile(r"\d")
_META_CHARS = 160
# Not what the shopper pays: never the "price" of the JSON-LD or the meta description
# when the sale price itself is not among the facts the page's text backs.
_NOT_SALE_PRICE = re.compile(
    r"정가|소비자가|권장|할인\s*전|원가|당\s*가격|단위|list|original|regular|msrp|unit",
    re.IGNORECASE,
)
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
    # A value nobody reviewed goes into the table only if a text of the page carries it:
    # one found only in an image's alt or a <script> would fail the whole copy's fact check.
    in_text = {
        loc.fact_key for loc in report.fact_locations if loc.in_raw_text or loc.in_rendered_text
    }
    usable = truth.updated(
        facts=tuple(fact for fact in truth.facts if fact.reviewed or fact.key in in_text)
    )
    applied: list[AppliedFix] = []
    skipped: list[SkippedFix] = []
    rows: list[Fact] = []
    for fix_type, keys in _fact_fixes(usable, causes, wanted):
        if not keys:
            skipped.append(
                SkippedFix(fix_type=fix_type, reason=_no_fact_reason(fix_type, truth, causes))
            )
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
    supported = truth.updated(facts=tuple(_supported(truth, causes)))
    for fix_type in (FixType.PRODUCT_JSONLD, FixType.META_DESCRIPTION):
        if fix_type in wanted:
            html, outcome = _head_fix(fix_type, html, raw_html, supported)
            if isinstance(outcome, AppliedFix):
                applied.append(outcome)
            else:
                skipped.append(outcome)
    return FixResult(html=html, applied=tuple(applied), skipped=tuple(skipped))


def _no_fact_reason(fix_type: FixType, truth: GroundTruth, causes: dict[str, FactCause]) -> str:
    """Image-only facts nobody reviewed are left alone: say so, they do look fixable."""
    unreviewed = sum(
        causes.get(fact.key) is FactCause.IMAGE_ONLY and not fact.reviewed for fact in truth.facts
    )
    if fix_type is FixType.TEXT_FOR_HIDDEN and unreviewed:
        return (
            f"이미지에만 있는 정답 {unreviewed}개는 사람이 검수한 뒤에만 텍스트로 옮깁니다 "
            "(자동으로 읽은 값은 옮기지 않음)."
        )
    return "해당하는 정답 항목이 없습니다."


def _supported(truth: GroundTruth, causes: dict[str, FactCause]) -> list[Fact]:
    """Facts some text of this snapshot backs (or a person read off an image): the
    only ones the head fixes may restate, like the table (a NOT_FOUND value may
    be stale, and nothing checks what goes into <head> afterwards)."""
    return [
        fact
        for fact in truth.facts
        if causes.get(fact.key) in _BACKED_CAUSES
        or (causes.get(fact.key) is FactCause.IMAGE_ONLY and fact.reviewed)
    ]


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
    amount = won_amount(price.value)
    if amount is None:
        return None
    return {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": name.value,
        "offers": {"@type": "Offer", "price": amount, "priceCurrency": "KRW"},
    }


def won_amount(value: str) -> str | None:
    """The one won amount in `value` as digits, or None when there is none or more
    than one ("16,990원 (10% 할인)" -> "16990"; a range or a per-unit price -> None)."""
    if ("원" not in value and "₩" not in value) or _KOREAN_UNIT.search(value):
        return None  # "1만 6,990원" is not 6,990: leave Korean-unit amounts alone
    amounts = {
        match.group(1).replace(",", "")
        for match in _WON_AMOUNT.finditer(value)
        if "원" in match.group(0) or "₩" in match.group(0)
    }
    return amounts.pop() if len(amounts) == 1 else None


def meta_content(truth: GroundTruth) -> str:
    picks = [
        _first(truth, FactCategory.NAME),
        _sale_price(truth),
        _first(truth, FactCategory.SHIPPING),
    ]
    specs = [fact for fact in truth.facts if fact.category is FactCategory.SPEC][:2]
    parts = [picks[0].value] if picks[0] else []
    parts.extend(f"{fact.label} {fact.value}" for fact in (*picks[1:], *specs) if fact)
    return _fitted(parts)


def _fitted(parts: list[str]) -> str:
    """As many whole parts as fit. Cutting at the limit could end inside a number
    ("18,9"), which is a number the page does not have."""
    kept: list[str] = []
    for part in parts:
        if len(" · ".join([*kept, part])) > _META_CHARS:
            break
        kept.append(part)
    if kept or not parts:
        return " · ".join(kept)
    words = parts[0][:_META_CHARS].rsplit(None, 1)  # a name longer than the limit
    return words[0] if len(words) > 1 else parts[0][:_META_CHARS]


def _sale_price(truth: GroundTruth) -> Fact | None:
    prices = [
        fact
        for fact in truth.facts
        if fact.category is FactCategory.PRICE and _DIGITS.search(fact.value)
    ]
    sale = [fact for fact in prices if "sale" in fact.key or "판매" in fact.label]
    other = [fact for fact in prices if not _NOT_SALE_PRICE.search(f"{fact.key} {fact.label}")]
    return next(iter(sale or other), None)


def _first(truth: GroundTruth, category: FactCategory) -> Fact | None:
    return next((fact for fact in truth.facts if fact.category is category), None)
