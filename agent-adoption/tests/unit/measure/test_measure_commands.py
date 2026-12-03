import csv
from pathlib import Path
from typing import Any

import pytest

from agent_adoption import cli_measure
from agent_adoption.cli import EXIT_OK, EXIT_SOME_FAILED, EXIT_USAGE, main
from agent_adoption.measure.claude_code_llm import ClaudeCodeLlm
from agent_adoption.measure.llm import AnthropicLlm
from agent_adoption.models import AccuracyReport, GroundTruth
from agent_adoption.store import ACCURACY_FILE, truth_path

from ..pages import PageBuilder
from .fakes import FakeLlm

RAW = "<html><body><p>판매가 16,990원</p></body></html>"
RENDERED = "두유 판매가 16,990원 용량 190mL"
FACTS = {
    "facts": [
        {
            "key": "sale_price",
            "label": "판매가",
            "value": "16,990원",
            "category": "price",
            "question": "판매가는?",
            "from_image": False,
        },
        {
            "key": "volume",
            "label": "용량",
            "value": "190mL",
            "category": "spec",
            "question": "용량은?",
            "from_image": False,
        },
    ]
}


def respond(request: Any) -> dict[str, Any]:
    if "facts" in request.schema["properties"]:
        return FACTS
    return {"answers": [{"key": "q1", "answer": "16990원"}]}  # q1: sale_price


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch) -> FakeLlm:
    fake = FakeLlm(respond)
    monkeypatch.setattr(cli_measure, "make_llm", lambda *_: fake)
    return fake


def test_truth_then_accuracy_from_the_command_line(
    pages: PageBuilder, tmp_path: Path, llm: FakeLlm, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, snapshot = pages.build(RAW, RENDERED)
    truth_dir = tmp_path / "truth"

    assert main(["truth", str(directory), "--truth", str(truth_dir)]) == EXIT_OK
    out = capsys.readouterr().out
    assert "판매가: 16,990원" in out and "비용 $" in out
    saved = GroundTruth.model_validate_json(truth_path(truth_dir, snapshot.url).read_text("utf-8"))
    assert len(saved.facts) == 2

    assert main(["accuracy", str(directory), "--truth", str(truth_dir)]) == EXIT_OK
    out = capsys.readouterr().out
    assert "인지 정확도: 50% (1/2)" in out
    assert "원인: JS 의존" in out  # 190mL is only in the rendered text
    report = AccuracyReport.model_validate_json((directory / ACCURACY_FILE).read_text("utf-8"))
    assert report.accuracy == 0.5


def test_existing_truth_is_kept_unless_overwrite(
    pages: PageBuilder, tmp_path: Path, llm: FakeLlm, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, _ = pages.build(RAW, RENDERED)
    args = ["truth", str(directory), "--truth", str(tmp_path / "truth")]
    main(args)
    main(args)
    assert len(llm.requests) == 1
    assert "건너뜀" in capsys.readouterr().out
    main([*args, "--overwrite"])
    assert len(llm.requests) == 2


def test_accuracy_without_truth_fails_that_page(
    pages: PageBuilder, tmp_path: Path, llm: FakeLlm, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, _ = pages.build(RAW, RENDERED)
    assert main(["accuracy", str(directory), "--truth", str(tmp_path)]) == EXIT_SOME_FAILED
    assert "정답이 없습니다" in capsys.readouterr().out


def test_api_backend_needs_an_api_key(
    pages: PageBuilder, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    directory, _ = pages.build(RAW, RENDERED)
    assert main(["truth", str(directory), "--backend", "api"]) == EXIT_USAGE
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().out


def test_backend_picks_the_model_client(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert isinstance(cli_measure.make_llm("max"), ClaudeCodeLlm)  # needs no API key
    assert cli_measure.make_llm("api") is None
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert isinstance(cli_measure.make_llm("api"), AnthropicLlm)
    assert cli_measure.DEFAULT_BACKEND == "max"


def test_openrouter_backend_needs_its_own_key(monkeypatch: pytest.MonkeyPatch) -> None:
    from agent_adoption.measure.openrouter_llm import OpenRouterLlm

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="OPENROUTER_API_KEY"):
        cli_measure.make_llm("openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    assert isinstance(cli_measure.make_llm("openrouter"), OpenRouterLlm)


def test_backend_flag_reaches_make_llm(
    pages: PageBuilder, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    chosen: list[str] = []

    def make(backend: str) -> FakeLlm:
        chosen.append(backend)
        return FakeLlm(respond)

    monkeypatch.setattr(cli_measure, "make_llm", make)
    directory, _ = pages.build(RAW, RENDERED)
    main(["truth", str(directory), "--truth", str(tmp_path)])
    main(["truth", str(directory), "--truth", str(tmp_path), "--backend", "api", "--overwrite"])
    assert chosen == ["max", "api"]


def test_review_sheet_round_trip_from_the_command_line(
    pages: PageBuilder, tmp_path: Path, llm: FakeLlm, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, snapshot = pages.build(RAW, RENDERED)
    truth_dir = tmp_path / "truth"
    main(["truth", str(directory), "--truth", str(truth_dir)])
    sheet = tmp_path / "review.csv"

    assert main(["export-review", "--truth", str(truth_dir), "--out", str(sheet)]) == EXIT_OK
    with sheet.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    rows[0]["일치(O/X)"] = "O"
    with sheet.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    assert main(["import-review", str(sheet), "--truth", str(truth_dir)]) == EXIT_OK

    assert "확인 1개" in capsys.readouterr().out
    saved = GroundTruth.model_validate_json(truth_path(truth_dir, snapshot.url).read_text("utf-8"))
    assert [fact.reviewed for fact in saved.facts] == [True, False]
