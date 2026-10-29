import functools
from pathlib import Path
from typing import Any

import pytest

from agent_adoption import cli_compete
from agent_adoption.cli import EXIT_OK, EXIT_SOME_FAILED, EXIT_USAGE, main
from agent_adoption.compete.arena import build_arena
from agent_adoption.measure.llm import LlmRequest
from agent_adoption.models import MeasurementSet
from agent_adoption.store import ADOPTION_FILE, find_queries, save_model, truth_path

from ..measure.fakes import FakeLlm
from ..pages import PageBuilder, fact, truth
from .helpers import FakeCollect, FakeSearch, hit

RAW = "<html><head><title>매일두유</title></head><body><p>판매가 16,990원</p></body></html>"


def respond(request: LlmRequest) -> dict[str, Any]:
    if "queries" in request.schema["properties"]:  # type: ignore[operator]
        return {"queries": [{"text": "2만원대 두유 추천", "rationale": "가격대"}]}
    return {"action": "recommend", "fetch": [], "recommend": "r1", "reason": "첫 결과"}


@pytest.fixture
def setup(pages: PageBuilder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    monkeypatch.setattr(cli_compete, "make_llm", lambda *_: FakeLlm(respond))
    search = FakeSearch((hit(1, "https://rival.example.com/p/9"),))
    monkeypatch.setattr(cli_compete, "SerpApiSearch", lambda key: search)
    monkeypatch.setattr(
        cli_compete, "build_arena", functools.partial(build_arena, collect=FakeCollect(pages))
    )
    monkeypatch.setenv("SERPAPI_API_KEY", "test-key")
    directory, snapshot = pages.build(RAW, "판매가 16,990원")
    truth_dir = tmp_path / "truth"
    target = truth_path(truth_dir, snapshot.url)
    save_model(target.parent, target.name, truth(fact("sale_price", "16,990원")))
    return directory, truth_dir


def test_queries_arena_adoption_from_the_command_line(
    setup: tuple[Path, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, truth_dir = setup
    queries, arenas = tmp_path / "queries", tmp_path / "arenas"
    common = ["--queries", str(queries), "--arenas", str(arenas)]

    assert main(["queries", str(directory), "--truth", str(truth_dir), *common]) == EXIT_OK
    assert main(["queries", str(directory), "--truth", str(truth_dir), *common]) == EXIT_OK
    assert "건너뜀" in capsys.readouterr().out
    sheet = tmp_path / "q.csv"
    assert main(["export-queries", "--queries", str(queries), "--out", str(sheet)]) == EXIT_OK
    assert main(["import-queries", str(sheet), "--queries", str(queries)]) == EXIT_OK

    assert main(["arena", str(directory), *common]) == EXIT_OK
    assert main(["arena", str(directory), *common]) == EXIT_OK  # frozen: skipped
    assert "건너뜀" in capsys.readouterr().out

    assert main(["adoption", str(directory), "--arenas", str(arenas), "--trials", "2"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "채택률     : 50% (1/2)" in out  # r1 is ours only in trial 0
    saved = MeasurementSet.model_validate_json((directory / ADOPTION_FILE).read_text("utf-8"))
    assert saved.adoption[0].query == "2만원대 두유 추천"
    assert [run.adopted for run in saved.adoption[0].runs] == [True, False]
    query_set = find_queries(saved.adoption[0].runs[0].recommended_url or "", queries)
    assert query_set is not None and query_set.queries[0].text == saved.adoption[0].query


def test_missing_inputs_fail_per_page(
    setup: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory, _ = setup
    empty = tmp_path / "empty"
    assert main(["queries", str(directory), "--truth", str(empty), "--queries", str(empty)]) == (
        EXIT_SOME_FAILED
    )
    assert main(["arena", str(directory), "--queries", str(empty)]) == EXIT_SOME_FAILED
    assert main(["adoption", str(directory), "--arenas", str(empty)]) == EXIT_SOME_FAILED
    monkeypatch.delenv("SERPAPI_API_KEY")
    assert main(["arena", str(directory)]) == EXIT_USAGE
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n", encoding="utf-8")
    assert main(["import-queries", str(bad)]) == EXIT_USAGE
    assert main(["export-queries", "--out", str(tmp_path), "--queries", str(empty)]) == EXIT_USAGE


def test_api_backend_without_a_key(
    setup: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    directory, _ = setup
    monkeypatch.setattr(cli_compete, "make_llm", lambda *_: None)
    assert main(["queries", str(directory), "--backend", "api"]) == EXIT_USAGE
    assert main(["adoption", str(directory), "--backend", "api"]) == EXIT_USAGE
