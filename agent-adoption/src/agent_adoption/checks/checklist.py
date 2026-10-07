"""Lighthouse-like checklist, judged on what the agent receives rather than the render.

Each item passes, fails, or cannot be checked (None: no usable raw page, site file
not collected). Failed items also produce a finding with a recommendation.
"""

from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from agent_adoption.checks import recommendations as rec
from agent_adoption.checks.html_signals import (
    image_alt_coverage,
    meta_description,
    page_title,
    product_jsonld,
)
from agent_adoption.checks.page_texts import PageTexts
from agent_adoption.checks.robots import BotPurpose, blocked_ai_bots
from agent_adoption.models import (
    ChecklistItem,
    PageSnapshot,
    Severity,
    SiteFile,
    Stage,
    StaticFinding,
)

NO_RAW_PAGE = "에이전트가 원본 HTML을 받지 못해 확인할 수 없음"
NOT_COLLECTED = "수집하지 않음 (사이트 파일 수집 전 스냅샷)"
_DETAIL_CHARS = 80


@dataclass(frozen=True)
class CheckOutcome:
    item: ChecklistItem
    finding: StaticFinding | None = None


def run_checklist(texts: PageTexts, snapshot: PageSnapshot) -> tuple[CheckOutcome, ...]:
    html = texts.raw_html if texts.agent_got_page else None
    html_outcomes = (
        check(html, texts) if html is not None else CheckOutcome(_item(code, None, NO_RAW_PAGE))
        for code, check in _HTML_CHECKS
    )
    return (
        *html_outcomes,
        # Rules apply to the page the agent ended up on, after redirects.
        _robots_ai(snapshot.robots_txt, texts.robots_txt, snapshot.raw.final_url or snapshot.url),
        _llms_txt(snapshot.llms_txt),
    )


_LABELS = {
    "jsonld_product": "JSON-LD 상품 정보 (이름·가격)",
    "image_alt": "이미지 alt",
    "title": "페이지 제목 (<title>)",
    "meta_description": "meta description",
    "robots_ai": "robots.txt: AI 검색·사용자 에이전트 허용",
    "llms_txt": "llms.txt",
}


def _jsonld_product(html: str, texts: PageTexts) -> CheckOutcome:
    found = product_jsonld(html)
    if found.complete:
        return CheckOutcome(_item("jsonld_product", True, "Product 이름·가격 있음"))
    if not found.has_product:
        detail = "Product JSON-LD 없음"
    elif found.has_name and found.has_price:
        detail = "이름과 가격이 같은 Product에 함께 있지 않음"
    else:
        parts = (("이름", found.has_name), ("가격", found.has_price))
        missing = [name for name, present in parts if not present]
        detail = f"Product는 있으나 {'·'.join(missing)} 없음"
    if texts.rendered_html and product_jsonld(texts.rendered_html).complete:
        detail += " (렌더링 후에는 있음: JavaScript로 삽입되어 에이전트는 못 봄)"
    if found.invalid_blocks:
        detail += f", JSON 문법 오류 블록 {found.invalid_blocks}개"
    return _failed("jsonld_product", detail, Severity.WARNING, rec.JSONLD_PRODUCT)


def _image_alt(html: str, texts: PageTexts) -> CheckOutcome:
    coverage = image_alt_coverage(html)
    if coverage.total == 0:
        return CheckOutcome(_item("image_alt", True, "원본 HTML에 이미지 없음"))
    if coverage.missing == 0:
        detail = f"이미지 {coverage.total}개 모두 alt 있음 (빈 alt {coverage.empty}개)"
        return CheckOutcome(_item("image_alt", True, detail))
    detail = f"이미지 {coverage.total}개 중 {coverage.missing}개 alt 없음"
    return _failed("image_alt", detail, Severity.WARNING, rec.IMAGE_ALT)


def _title(html: str, texts: PageTexts) -> CheckOutcome:
    title = page_title(html)
    if title is None:
        return _failed("title", "<title> 없음", Severity.WARNING, rec.TITLE)
    return CheckOutcome(_item("title", True, title[:_DETAIL_CHARS]))


def _meta_description(html: str, texts: PageTexts) -> CheckOutcome:
    description = meta_description(html)
    if description is None:
        detail = "meta description 없음"
        return _failed("meta_description", detail, Severity.WARNING, rec.META_DESCRIPTION)
    return CheckOutcome(_item("meta_description", True, description[:_DETAIL_CHARS]))


_HTML_CHECKS: tuple[tuple[str, Callable[[str, PageTexts], CheckOutcome]], ...] = (
    ("jsonld_product", _jsonld_product),
    ("image_alt", _image_alt),
    ("title", _title),
    ("meta_description", _meta_description),
)


def _robots_ai(site_file: SiteFile | None, robots_txt: str | None, page_url: str) -> CheckOutcome:
    unknown = _site_file_unknown("robots_ai", site_file) or _robots_unusable(
        site_file, robots_txt, page_url
    )
    if unknown is not None:
        return unknown
    if robots_txt is None:  # the site has no robots.txt: nothing is disallowed
        return CheckOutcome(_item("robots_ai", True, "robots.txt 없음: 모든 봇 허용"))
    try:
        blocked = blocked_ai_bots(robots_txt, page_url)
    except Exception as exc:  # third-party parser on arbitrary site content
        return CheckOutcome(_item("robots_ai", None, f"robots.txt 해석 실패: {exc}"))
    cut = " (500KiB 초과: 앞부분만 검사)" if site_file and site_file.truncated else ""
    answering = [bot.token for bot in blocked if bot.purpose is not BotPurpose.TRAINING]
    training = [bot.token for bot in blocked if bot.purpose is BotPurpose.TRAINING]
    if answering:
        detail = f"차단: {', '.join(answering)}"
        if training:
            detail += f" (학습용 크롤러도 차단: {', '.join(training)})"
        return _failed("robots_ai", detail + cut, Severity.CRITICAL, rec.ROBOTS_AI)
    if training:
        detail = f"학습용 크롤러만 차단: {', '.join(training)}{cut}"
        finding = _finding(
            "robots_ai", f"{detail}. 사이트 정책이며 AI 검색·답변 노출에는 영향 없음", Severity.INFO
        )
        return CheckOutcome(_item("robots_ai", True, detail), finding)
    return CheckOutcome(_item("robots_ai", True, f"AI 봇 차단 없음{cut}"))


def _robots_unusable(
    site_file: SiteFile | None, robots_txt: str | None, page_url: str
) -> CheckOutcome | None:
    if site_file is None:
        return None
    page_site, file_site = urlsplit(page_url), urlsplit(site_file.url)
    if (page_site.scheme, page_site.netloc) != (file_site.scheme, file_site.netloc):
        detail = f"페이지가 다른 호스트({page_site.netloc})로 이동해 수집한 robots.txt가 맞지 않음"
        return CheckOutcome(_item("robots_ai", None, detail))
    if site_file.found and robots_txt is None:
        return CheckOutcome(_item("robots_ai", None, "robots.txt를 받았지만 저장된 파일이 없음"))
    return None


def _llms_txt(site_file: SiteFile | None) -> CheckOutcome:
    unknown = _site_file_unknown("llms_txt", site_file)
    if unknown is not None:
        return unknown
    if site_file is not None and site_file.found:
        return CheckOutcome(_item("llms_txt", True, "있음"))
    return _failed("llms_txt", "없음", Severity.INFO, rec.LLMS_TXT)


def _site_file_unknown(code: str, site_file: SiteFile | None) -> CheckOutcome | None:
    if site_file is None:
        return CheckOutcome(_item(code, None, NOT_COLLECTED))
    if site_file.error is not None:
        return CheckOutcome(_item(code, None, f"받지 못함: {site_file.error}"))
    return None


def _item(code: str, passed: bool | None, detail: str) -> ChecklistItem:
    return ChecklistItem(code=code, label=_LABELS[code], passed=passed, detail=detail)


def _failed(code: str, detail: str, severity: Severity, recommendation: str) -> CheckOutcome:
    finding = _finding(code, f"{_LABELS[code]}: {detail}", severity, recommendation)
    return CheckOutcome(_item(code, False, detail), finding)


def _finding(
    code: str, message: str, severity: Severity, recommendation: str | None = None
) -> StaticFinding:
    return StaticFinding(
        code=code,
        stage=Stage.LIGHTHOUSE_LIKE,
        severity=severity,
        message=message,
        recommendation=recommendation,
    )
