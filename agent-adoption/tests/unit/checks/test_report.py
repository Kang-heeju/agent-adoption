import pytest

from agent_adoption.checks.report import run_static_check
from agent_adoption.config import WebFetchConfig
from agent_adoption.models import ExtractionMode, FactCause, Severity, Stage, StaticCheckReport

from ..pages import PageBuilder, fact, truth

FILLER = "<p>" + "상품 설명 문장입니다. " * 60 + "</p>"


def report_for(pages: PageBuilder, raw_html: str | None, rendered: str | None, **kwargs: object):  # type: ignore[no-untyped-def]
    facts = kwargs.pop("facts", None)
    directory, snapshot = pages.build(raw_html, rendered, **kwargs)  # type: ignore[arg-type]
    return run_static_check(directory, snapshot, facts)  # type: ignore[arg-type]


def codes(report: StaticCheckReport) -> list[str]:
    return [finding.code for finding in report.findings]


def test_blocked_page_reports_that_only_ai_is_refused(pages: PageBuilder) -> None:
    rendered = "판매가 16,990원 " * 100
    report = report_for(pages, "<html>Access Denied</html>", rendered, blocked=True)
    first = report.findings[0]
    assert first.code == "blocked"
    assert first.stage is Stage.BLOCKED and first.severity is Severity.CRITICAL
    assert first.evidence is not None and "브라우저로는 열림" in first.evidence
    assert report.metrics is None


def test_error_response_is_reported_as_not_received(pages: PageBuilder) -> None:
    report = report_for(pages, None, None, status_code=500, raw_error="HTTP 500 오류 응답")
    assert codes(report)[0] == "blocked"
    assert report.findings[0].evidence is not None
    assert "HTTP 500" in report.findings[0].evidence


def test_mostly_javascript_page_is_flagged(pages: PageBuilder) -> None:
    raw = "<html><body><div id='app'>로딩 중</div></body></html>"
    rendered = "스피커 판매가 24,900원 " * 80
    report = report_for(pages, raw, rendered)
    js = next(finding for finding in report.findings if finding.code == "js_dependent")
    assert js.severity is Severity.CRITICAL
    assert report.metrics is not None
    assert report.metrics.raw_text_chars < report.metrics.rendered_text_chars  # type: ignore[operator]


def test_page_readable_without_javascript_is_not_flagged(pages: PageBuilder) -> None:
    raw = f"<html><body>{FILLER}</body></html>"
    report = report_for(pages, raw, "상품 설명 문장입니다. " * 60)
    assert "js_dependent" not in codes(report)
    assert "truncated" not in codes(report)


def test_truncation_reports_how_much_was_cut(pages: PageBuilder) -> None:
    config = WebFetchConfig(mode=ExtractionMode.FULL, max_chars=300)
    report = report_for(pages, f"<html><body>{FILLER}</body></html>", None, config=config)
    truncated = next(finding for finding in report.findings if finding.code == "truncated")
    assert truncated.stage is Stage.TRUNCATED
    assert "300" in truncated.message


def test_main_content_extraction_that_drops_most_text_is_flagged(pages: PageBuilder) -> None:
    article = "<article><h1>두유</h1>" + "<p>고소한 두유 설명 문장입니다.</p>" * 20 + "</article>"
    menus = "<nav>" + "<a>카테고리 메뉴 항목</a>" * 300 + "</nav>"
    config = WebFetchConfig(mode=ExtractionMode.MAIN_CONTENT, min_main_chars=50)
    report = report_for(pages, f"<html><body>{menus}{article}</body></html>", None, config=config)
    assert "conversion_loss" in codes(report)


def test_facts_are_located_and_summarized_by_cause(pages: PageBuilder) -> None:
    raw = "<html><body><p>판매가 16,990원</p><script>var v='블루투스 5.3';</script></body></html>"
    facts = truth(
        fact("price", "16,990원"),
        fact("bluetooth", "블루투스 5.3"),
        fact("spec_image", "출력 10W", from_image=True),
    )
    report = report_for(pages, raw, "판매가 16,990원 블루투스 5.3", facts=facts)

    causes = {location.fact_key: location.cause for location in report.fact_locations}
    assert causes == {
        "price": FactCause.DELIVERED,
        "bluetooth": FactCause.JS_DEPENDENT,
        "spec_image": FactCause.IMAGE_ONLY,
    }
    by_code = {finding.code: finding for finding in report.findings}
    assert by_code["facts_js_dependent"].evidence == "bluetooth(블루투스 5.3)"
    assert by_code["facts_image_only"].severity is Severity.CRITICAL
    assert "facts_delivered" not in by_code


def test_findings_are_sorted_most_severe_first(pages: PageBuilder) -> None:
    raw = "<html><body><div id='app'>로딩 중</div></body></html>"
    report = report_for(pages, raw, "스피커 판매가 24,900원 " * 80)
    order = [Severity.CRITICAL, Severity.WARNING, Severity.INFO]
    ranks = [order.index(finding.severity) for finding in report.findings]
    assert ranks == sorted(ranks)
    assert report.checklist  # the Lighthouse-like items always come along


def test_ground_truth_for_another_page_is_rejected(pages: PageBuilder) -> None:
    other = truth(fact("price", "1원")).model_copy(update={"url": "https://other.example.com/"})
    with pytest.raises(ValueError, match="URL"):
        report_for(pages, "<html></html>", None, facts=other)


def test_failed_conversion_means_the_agent_had_nothing_to_read(pages: PageBuilder) -> None:
    directory, snapshot = pages.build(
        "<html><body>판매가 16,990원</body></html>", "판매가 16,990원"
    )
    assert snapshot.webfetch is not None
    broken = snapshot.updated(
        webfetch=snapshot.webfetch.updated(error="마크다운 변환 실패: RecursionError")
    )
    report = run_static_check(directory, broken, truth(fact("price", "16,990원")))
    assert report.metrics is None
    assert report.findings[0].code == "blocked"
    assert "변환" in report.findings[0].message
    assert (
        report.findings[0].evidence is not None and "RecursionError" in report.findings[0].evidence
    )
