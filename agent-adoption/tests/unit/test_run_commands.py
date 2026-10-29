import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from agent_adoption import cli_run
from agent_adoption.cli import EXIT_OK, EXIT_SOME_FAILED, EXIT_USAGE, main
from agent_adoption.errors import InvalidUrlError
from agent_adoption.models import AnalysisResult, EffectsReport
from agent_adoption.pipeline import RunOptions, RunResult
from agent_adoption.store import save_model, truth_path

from .improve.test_apply import SHORT
from .improve.test_compare import reader
from .improve.test_fixes import RAW, RENDERED, TRUTH
from .measure.fakes import FakeLlm
from .pages import URL, PageBuilder


def test_run_prints_each_page_and_reports_bad_urls(
    pages: PageBuilder, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[RunOptions] = []

    async def fake_run(url: str, options: RunOptions, **kwargs: Any) -> RunResult:
        seen.append(options)
        if url.startswith("ftp"):
            raise InvalidUrlError("http 또는 https로 시작하는 URL만 분석할 수 있습니다.")
        kwargs["progress"]("collect")
        directory, snapshot = pages.build(RAW, RENDERED)
        result = AnalysisResult(
            run_id="r",
            url=url,
            created_at=datetime.now(UTC),
            snapshot=snapshot,
            errors=("SERPAPI_API_KEY가 없어 채택률 측정을 건너뛰었습니다.",),
        )
        return RunResult(directory=directory, result=result)

    monkeypatch.setattr(cli_run, "run_pipeline", fake_run)
    monkeypatch.setattr(cli_run, "make_llm", lambda *_: None)
    monkeypatch.delenv("SERPAPI_API_KEY", raising=False)
    code = main(["run", URL, "ftp://x", "--trials", "2", "--no-adoption", "--allow-private"])
    out = capsys.readouterr().out
    assert code == EXIT_SOME_FAILED
    assert "· collect" in out and "참고: SERPAPI_API_KEY" in out and "실패       : http" in out
    assert seen[0].measure.trials == 2 and not seen[0].adoption
    assert seen[0].collect.allow_private


def test_effects_from_the_command_line(
    pages: PageBuilder,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli_run, "make_llm", lambda *_: FakeLlm(reader))
    directory, snapshot = pages.build(RAW, RENDERED, config=SHORT)
    truth_dir = tmp_path / "truth"
    target = truth_path(truth_dir, snapshot.url)
    save_model(target.parent, target.name, TRUTH)

    assert main(["effects", str(directory), "--truth", str(truth_dir), "--trials", "1"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "[text_for_hidden] 인지 정확도" in out and "[llm_summary] 적용 안 함" in out
    report = EffectsReport.model_validate_json((directory / "effects.json").read_text("utf-8"))
    assert report.url == snapshot.url
    assert main(["effects", str(directory), "--truth", str(tmp_path / "no")]) == EXIT_SOME_FAILED
    monkeypatch.setattr(cli_run, "make_llm", lambda *_: None)
    assert main(["effects", str(directory), "--backend", "api"]) == EXIT_USAGE


def test_serve_builds_the_app_with_the_dns_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def fake_uvicorn_run(app: Any, host: str, port: int) -> None:
        captured.update(app=app, host=host, port=port)

    monkeypatch.setitem(sys.modules, "uvicorn", SimpleNamespace(run=fake_uvicorn_run))
    monkeypatch.setattr(cli_run, "make_llm", lambda *_: None)
    monkeypatch.setenv("SERPAPI_API_KEY", "k")
    assert main(["serve", "--port", "8123"]) == EXIT_OK
    assert captured["host"] == "127.0.0.1" and captured["port"] == 8123
    assert captured["app"].title == "agent-adoption"
