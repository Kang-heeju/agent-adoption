from pathlib import Path

import pytest

from agent_adoption import cli_improve
from agent_adoption.cli import EXIT_OK, EXIT_SOME_FAILED, EXIT_USAGE, main
from agent_adoption.cli_improve import COMPARISON_FILE, parse_fixes
from agent_adoption.models import Comparison, FixType
from agent_adoption.store import save_model, truth_path

from ..measure.fakes import FakeLlm
from ..pages import PageBuilder
from .test_apply import SHORT
from .test_compare import reader
from .test_fixes import RAW, RENDERED, TRUTH


@pytest.fixture
def page(pages: PageBuilder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    monkeypatch.setattr(cli_improve, "make_llm", lambda *_: FakeLlm(reader))
    directory, snapshot = pages.build(RAW, RENDERED, config=SHORT)
    truth_dir = tmp_path / "truth"
    target = truth_path(truth_dir, snapshot.url)
    save_model(target.parent, target.name, TRUTH)
    return directory, truth_dir


def test_improve_then_compare_from_the_command_line(
    page: tuple[Path, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, truth_dir = page
    truth = ["--truth", str(truth_dir)]
    assert (
        main(["improve", str(directory), *truth, "--fixes", "text_for_hidden,front_load"])
        == EXIT_OK
    )
    out = capsys.readouterr().out
    assert "[text_for_hidden]" in out and "사실 불변  : 통과" in out

    args = ["compare", str(directory), *truth, "--trials", "1", "--arenas", str(tmp_path / "none")]
    assert main(args) == EXIT_OK
    out = capsys.readouterr().out
    assert "--- 수정 전" in out and "전후 비교  : 인지 정확도" in out
    saved = Comparison.model_validate_json((directory / COMPARISON_FILE).read_text("utf-8"))
    assert saved.tests[0].metric == "accuracy"
    assert main([*args, "--no-adoption"]) == EXIT_OK


def test_failures_and_bad_input(
    page: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory, truth_dir = page
    assert main(["improve", str(directory), "--fixes", "nope"]) == EXIT_USAGE
    assert main(["improve", str(directory), "--truth", str(tmp_path / "x")]) == EXIT_SOME_FAILED
    assert (
        main(["compare", str(directory), "--truth", str(truth_dir)]) == EXIT_SOME_FAILED
    )  # no copy
    monkeypatch.setattr(cli_improve, "make_llm", lambda *_: None)
    assert main(["compare", str(directory), "--backend", "api"]) == EXIT_USAGE


def test_improve_reports_a_failed_invariance_check(
    page: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, truth_dir = page
    original = cli_improve.improve_snapshot

    async def broken(*args, **kwargs):  # type: ignore[no-untyped-def]
        target, improvement = await original(*args, **kwargs)
        bad = improvement.invariance.updated(passed=False, added_numbers=("9900",))
        return target, improvement.updated(invariance=bad)

    monkeypatch.setattr(cli_improve, "improve_snapshot", broken)
    assert main(["improve", str(directory), "--truth", str(truth_dir), "--no-llm"]) == (
        EXIT_SOME_FAILED
    )
    assert "실패 · 새 숫자 9900" in capsys.readouterr().out


def test_parse_fixes() -> None:
    assert parse_fixes("front_load, llm_summary,") == (FixType.FRONT_LOAD, FixType.LLM_SUMMARY)


def test_compare_with_another_model_saves_beside_the_main_result(
    page: tuple[Path, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The mid-tier check (week 7): same pages and copies, another model, another file."""
    directory, truth_dir = page
    truth = ["--truth", str(truth_dir)]
    assert main(["improve", str(directory), *truth, "--fixes", "text_for_hidden"]) == EXIT_OK
    args = ["compare", str(directory), *truth, "--trials", "1", "--no-adoption"]
    mid = [*args, "--model", "claude-sonnet-5-5", "--save-as", "comparison.mid.json"]
    assert main(mid) == EXIT_OK

    assert not (directory / COMPARISON_FILE).exists()
    saved = Comparison.model_validate_json((directory / "comparison.mid.json").read_text("utf-8"))
    assert saved.before.accuracy is not None and saved.after.accuracy is not None
    assert saved.before.accuracy.model == saved.after.accuracy.model == "claude-sonnet-5-5"
    assert "comparison.mid.json" in capsys.readouterr().out

    for bad in ("../outside.json", "sub/x.json", "notes.txt", ".json"):
        assert main([*args, "--save-as", bad]) == EXIT_USAGE
    assert "파일 이름" in capsys.readouterr().out
