import os
from pathlib import Path

import pytest

from agent_adoption import cli
from agent_adoption.env_file import DEFAULT_ENV_FILE, load_env_file


def test_loads_keys_from_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SERPAPI_API_KEY", "placeholder")  # so monkeypatch restores it after
    monkeypatch.delenv("SERPAPI_API_KEY")
    env = tmp_path / ".env"
    env.write_text('SERPAPI_API_KEY="from-file"\n# comment\n', encoding="utf-8")

    assert load_env_file(env)
    assert os.environ["SERPAPI_API_KEY"] == "from-file"


def test_shell_values_win_over_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SERPAPI_API_KEY", "from-shell")
    env = tmp_path / ".env"
    env.write_text("SERPAPI_API_KEY=from-file\n", encoding="utf-8")

    load_env_file(env)
    assert os.environ["SERPAPI_API_KEY"] == "from-shell"


def test_missing_file_is_fine(tmp_path: Path) -> None:
    assert not load_env_file(tmp_path / ".env")


def test_default_file_is_the_project_root() -> None:
    assert DEFAULT_ENV_FILE.name == ".env"
    assert (DEFAULT_ENV_FILE.parent / "pyproject.toml").is_file()


def test_console_entry_loads_the_env_file_before_running(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(cli, "load_env_file", lambda path: calls.append(f"env:{path}") or True)
    monkeypatch.setattr(cli, "main", lambda: calls.append("main") or 0)

    assert cli.run() == 0
    assert calls == [f"env:{DEFAULT_ENV_FILE}", "main"]
