from pathlib import Path

import pytest

from .pages import PageBuilder


@pytest.fixture
def pages(tmp_path: Path) -> PageBuilder:
    return PageBuilder(tmp_path)
