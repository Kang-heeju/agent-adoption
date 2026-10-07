import json
from pathlib import Path

import pytest

from agent_adoption.checks.checklist import run_checklist
from agent_adoption.checks.page_texts import load_page_texts
from agent_adoption.models import ChecklistItem, PageSnapshot, Severity, StaticFinding

from ..pages import PageBuilder, SiteFiles

PRODUCT_JSONLD = json.dumps(
    {"@type": "Product", "name": "스피커", "offers": {"price": "24900", "priceCurrency": "KRW"}}
)
GOOD_HEAD = (
    "<head><title>스피커 | 몰</title>"
    '<meta name="description" content="휴대용 블루투스 스피커">'
    f'<script type="application/ld+json">{PRODUCT_JSONLD}</script></head>'
)
GOOD_PAGE = f'<html>{GOOD_HEAD}<body><img src="a.jpg" alt="스피커"></body></html>'
BARE_PAGE = '<html><body><p>스피커</p><img src="a.jpg"><img src="b.jpg"></body></html>'
ALL_ALLOWED = SiteFiles(robots_txt="User-agent: *\nAllow: /\n", llms_txt="# 몰\n")

Results = dict[str, tuple[ChecklistItem, StaticFinding | None]]


def check(pages: PageBuilder, raw_html: str | None, **kwargs: object) -> Results:
    directory, snapshot = pages.build(raw_html, "스피커", **kwargs)  # type: ignore[arg-type]
    outcomes = run_checklist(load_page_texts(directory, snapshot), snapshot)
    return {outcome.item.code: (outcome.item, outcome.finding) for outcome in outcomes}


def test_a_well_marked_page_passes_every_item(pages: PageBuilder) -> None:
    results = check(pages, GOOD_PAGE, site_files=ALL_ALLOWED)
    assert [code for code, (item, _) in results.items() if not item.passed] == []
    assert all(finding is None for _, finding in results.values())


def test_a_bare_page_fails_the_html_items_with_findings(pages: PageBuilder) -> None:
    results = check(pages, BARE_PAGE, site_files=SiteFiles())
    for code in ("jsonld_product", "image_alt", "title", "meta_description", "llms_txt"):
        item, finding = results[code]
        assert item.passed is False, code
        assert finding is not None and finding.code == code
    assert results["image_alt"][0].detail == "이미지 2개 중 2개 alt 없음"
    assert results["llms_txt"][1] is not None
    assert results["llms_txt"][1].severity is Severity.INFO
    # No robots.txt at all means every bot is allowed.
    assert results["robots_ai"][0].passed is True


def test_jsonld_added_by_javascript_is_called_out(pages: PageBuilder) -> None:
    rendered_html = f"<html>{GOOD_HEAD}<body></body></html>"
    item, _ = check(pages, BARE_PAGE, rendered_html=rendered_html)["jsonld_product"]
    assert item.passed is False
    assert item.detail is not None and "JavaScript" in item.detail


def test_product_without_price_is_reported_as_such(pages: PageBuilder) -> None:
    script = '<script type="application/ld+json">{"@type": "Product", "name": "스피커"}</script>'
    item, _ = check(pages, f"<html><head>{script}</head></html>")["jsonld_product"]
    assert item.passed is False
    assert item.detail is not None and "가격" in item.detail


def test_name_and_price_split_across_products_do_not_pass(pages: PageBuilder) -> None:
    split = json.dumps(
        [{"@type": "Product", "name": "스피커"}, {"@type": "Product", "offers": {"price": "24900"}}]
    )
    script = f'<script type="application/ld+json">{split}</script>'
    item, _ = check(pages, f"<html><head>{script}</head></html>")["jsonld_product"]
    assert item.passed is False
    assert item.detail is not None and "같은 Product" in item.detail


@pytest.mark.parametrize(
    ("robots", "passed", "severity"),
    [
        ("User-agent: ChatGPT-User\nDisallow: /\n", False, Severity.CRITICAL),
        ("User-agent: GPTBot\nUser-agent: CCBot\nDisallow: /\n", True, Severity.INFO),
    ],
)
def test_robots_blocking_answers_is_critical_but_training_only_is_informational(
    pages: PageBuilder, robots: str, passed: bool, severity: Severity
) -> None:
    item, finding = check(pages, GOOD_PAGE, site_files=SiteFiles(robots_txt=robots))["robots_ai"]
    assert item.passed is passed
    assert finding is not None and finding.severity is severity


def test_items_that_cannot_be_checked_are_none_not_failures(pages: PageBuilder) -> None:
    results = check(pages, None)
    assert {code: item.passed for code, (item, _) in results.items()} == dict.fromkeys(
        results, None
    )
    assert all(finding is None for _, finding in results.values())


def test_blocked_page_html_is_not_judged(pages: PageBuilder) -> None:
    results = check(pages, BARE_PAGE, blocked=True, status_code=403)
    assert results["title"][0].passed is None


def test_robots_file_recorded_as_found_but_missing_on_disk_is_unknown(pages: PageBuilder) -> None:
    directory, snapshot = pages.build(GOOD_PAGE, "스피커", site_files=ALL_ALLOWED)
    (directory / "robots.txt").unlink()
    outcomes = run_checklist(load_page_texts(directory, snapshot), snapshot)
    robots = next(outcome.item for outcome in outcomes if outcome.item.code == "robots_ai")
    assert robots.passed is None


def robots_outcome(directory: Path, snapshot: PageSnapshot) -> ChecklistItem:
    outcomes = run_checklist(load_page_texts(directory, snapshot), snapshot)
    return next(outcome.item for outcome in outcomes if outcome.item.code == "robots_ai")


def test_robots_rules_apply_to_the_page_reached_after_redirects(pages: PageBuilder) -> None:
    robots = SiteFiles(robots_txt="User-agent: ChatGPT-User\nDisallow: /goods/\n")
    directory, snapshot = pages.build(GOOD_PAGE, "스피커", site_files=robots)
    redirected = snapshot.updated(
        raw=snapshot.raw.updated(final_url="https://shop.example.com/goods/1")
    )
    assert robots_outcome(directory, snapshot).passed is True
    assert robots_outcome(directory, redirected).passed is False


def test_robots_of_another_host_than_the_final_page_is_unknown(pages: PageBuilder) -> None:
    directory, snapshot = pages.build(GOOD_PAGE, "스피커", site_files=ALL_ALLOWED)
    moved = snapshot.updated(raw=snapshot.raw.updated(final_url="https://m.example.com/p/1"))
    item = robots_outcome(directory, moved)
    assert item.passed is None
    assert item.detail is not None and "m.example.com" in item.detail


def test_a_truncated_robots_file_says_only_its_start_was_read(pages: PageBuilder) -> None:
    directory, snapshot = pages.build(GOOD_PAGE, "스피커", site_files=ALL_ALLOWED)
    assert snapshot.robots_txt is not None
    cut = snapshot.updated(robots_txt=snapshot.robots_txt.updated(truncated=True))
    item = robots_outcome(directory, cut)
    assert item.passed is True
    assert item.detail is not None and "앞부분" in item.detail
