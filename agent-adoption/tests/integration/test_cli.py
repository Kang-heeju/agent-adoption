import json
from pathlib import Path

import pytest

from agent_adoption.cli import main
from agent_adoption.models import analysis_json_schema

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
