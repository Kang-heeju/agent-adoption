import csv
from pathlib import Path

import pytest

from agent_adoption.cli import EXIT_OK, EXIT_SOME_FAILED, EXIT_USAGE, main
from agent_adoption.models import StaticCheckReport
from agent_adoption.store import STATIC_CHECK_FILE, save_model
from agent_adoption.urls import snapshot_key

from ..pages import PageBuilder, SiteFiles, fact, truth

JS_PAGE = "<html><head><title>스피커</title></head><body><div id='app'>로딩</div></body></html>"
RENDERED = "스피커 판매가 16,990원 블루투스 5.3 " * 40


def test_check_prints_findings_and_saves_the_report(
    pages: PageBuilder, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, _ = pages.build(JS_PAGE, RENDERED, site_files=SiteFiles())
    assert main(["check", str(directory)]) == EXIT_OK

    out = capsys.readouterr().out
    assert "[치명] js_dependent" in out
    assert "처방:" in out
    assert "점검표" in out and "제목 O" in out and "llms.txt X" in out
    saved = StaticCheckReport.model_validate_json(
        (directory / STATIC_CHECK_FILE).read_text(encoding="utf-8")
    )
    assert saved.findings[0].code == "js_dependent"


def test_check_uses_ground_truth_from_a_directory(
    pages: PageBuilder, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, snapshot = pages.build(JS_PAGE, RENDERED)
    truth_dir = tmp_path / "truths"
    save_model(truth_dir, f"{snapshot_key(snapshot.url)}.json", truth(fact("price", "16,990원")))
    assert main(["check", str(directory), "--truth", str(truth_dir)]) == EXIT_OK
    out = capsys.readouterr().out
    assert "정답 위치" in out and "JS 의존 1" in out


def test_check_writes_a_summary_csv_for_many_pages(
    pages: PageBuilder, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pages.build(JS_PAGE, RENDERED)
    pages.build("<html>denied</html>", RENDERED, blocked=True, status_code=403)
    out_csv = tmp_path / "summary.csv"
    assert main(["check", str(pages.root), "--csv", str(out_csv)]) == EXIT_OK

    with out_csv.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["agent_view"] for row in rows] == ["O", "X"]
    assert rows[0]["title"] == "O"
    assert "js_dependent" in rows[0]["findings"]
    assert rows[1]["blocked_reason"] == "차단 페이지"
    assert rows[1]["title"] == "-"


def test_check_without_snapshots_is_a_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["check", str(tmp_path)]) == EXIT_USAGE
    assert "스냅샷" in capsys.readouterr().out


def test_mismatched_truth_fails_that_page_only(
    pages: PageBuilder, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, _ = pages.build(JS_PAGE, RENDERED)
    other = truth(fact("price", "1원")).model_copy(update={"url": "https://other.example.com/"})
    path = save_model(tmp_path, "other.json", other)
    assert main(["check", str(directory), "--truth", str(path)]) == EXIT_SOME_FAILED
    assert "실패" in capsys.readouterr().out
