import json
from pathlib import Path
from typing import Any

import pytest

from agent_adoption import cli_analyze
from agent_adoption.cli import main
from agent_adoption.models import AnalysisResult, GroundTruth, analysis_json_schema
from agent_adoption.store import save_model, truth_path

from ..unit.measure.fakes import FakeLlm

pytestmark = pytest.mark.integration

FAST_FLAGS = ["--allow-private", "--settle-ms", "100"]


def test_collect_prints_a_summary_and_saves_files(
    fixture_server: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    url = f"{fixture_server}/product_js_price.html"
    exit_code = main(["collect", url, "--out", str(tmp_path), *FAST_FLAGS])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "원본 HTML" in output
    assert "web fetch" in output
    assert list(tmp_path.rglob("snapshot.json"))


def test_collect_reads_urls_from_csv(
    fixture_server: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    csv_file = tmp_path / "pages.csv"
    csv_file.write_text(
        "번호,URL,몰\n"
        f"1,{fixture_server}/product_static.html,테스트몰\n"
        f"2,{fixture_server}/spa_shell.html,테스트몰\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    exit_code = main(
        ["collect", "--urls-file", str(csv_file), "--out", str(out_dir), "--no-render", *FAST_FLAGS]
    )
    assert exit_code == 0
    assert len(list(out_dir.rglob("snapshot.json"))) == 2
    assert "[2/2]" in capsys.readouterr().out


def test_invalid_url_exits_with_error_but_collects_the_rest(
    fixture_server: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    urls = ["ftp://nope", f"{fixture_server}/product_static.html"]
    exit_code = main(["collect", *urls, "--out", str(tmp_path), "--no-render", *FAST_FLAGS])
    output = capsys.readouterr().out
    assert exit_code == 1
    assert "http 또는 https" in output
    assert len(list(tmp_path.rglob("snapshot.json"))) == 1


def test_collect_without_urls_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["collect"]) == 2
    assert "URL" in capsys.readouterr().out


def test_schema_command_prints_the_analysis_schema(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["schema"]) == 0
    assert json.loads(capsys.readouterr().out) == analysis_json_schema()


def _facts_then_answers(request: Any) -> dict[str, Any]:
    if "facts" in request.schema["properties"]:
        return {
            "facts": [
                {
                    "key": "product_name",
                    "label": "상품명",
                    "value": "에어핏 무선이어폰 AF-10",
                    "category": "name",
                    "question": "상품명은?",
                    "from_image": False,
                },
                {
                    "key": "sale_price",
                    "label": "판매가",
                    "value": "129,000원",
                    "category": "price",
                    "question": "판매가는?",
                    "from_image": False,
                },
            ]
        }
    return {"answers": [{"key": "q1", "answer": "에어핏 무선이어폰 AF-10"}]}  # q1: product_name


def test_analyze_runs_every_step_on_one_url(
    fixture_server: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Week 2 milestone: one page gives a static check result and comprehension accuracy."""
    monkeypatch.setattr(cli_analyze, "make_llm", lambda *_: FakeLlm(_facts_then_answers))
    url = f"{fixture_server}/product_js_price.html"
    out_dir, truth_dir = tmp_path / "snapshots", tmp_path / "truth"
    args = ["analyze", url, "--out", str(out_dir), "--truth", str(truth_dir), "--allow-private"]

    assert main(args) == 0

    output = capsys.readouterr().out
    assert "인지 정확도: 50% (1/2)" in output
    assert "원인: JS 의존" in output  # the price is drawn by JavaScript
    [saved] = list(out_dir.rglob("analysis.json"))
    result = AnalysisResult.model_validate_json(saved.read_text(encoding="utf-8"))
    assert result.static_check is not None and result.ground_truth is not None
    assert result.baseline is not None and result.baseline.accuracy is not None
    assert list(truth_dir.glob("*.json"))


def test_analyze_records_a_failing_page_and_keeps_going(
    fixture_server: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli_analyze, "make_llm", lambda *_: FakeLlm(_facts_then_answers))
    broken, fine = (
        f"{fixture_server}/product_js_price.html",
        f"{fixture_server}/product_static.html",
    )
    truth_dir = tmp_path / "truth"
    target = truth_path(truth_dir, broken)  # a hand-edited truth file for another URL
    save_model(target.parent, target.name, GroundTruth(url="https://other.example.com/"))
    args = ["analyze", broken, fine, "--out", str(tmp_path / "s"), "--truth", str(truth_dir)]

    assert main([*args, "--allow-private"]) == 1

    output = capsys.readouterr().out
    assert "실패" in output and "정답 URL" in output
    assert len(list((tmp_path / "s").rglob("analysis.json"))) == 1
