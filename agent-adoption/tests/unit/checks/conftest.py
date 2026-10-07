from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_adoption.config import WebFetchConfig
from agent_adoption.models import (
    ExtractionMode,
    Fact,
    FactCategory,
    GroundTruth,
    PageSnapshot,
    RawFetchResult,
    RenderResult,
    WebFetchView,
)
from agent_adoption.store import Artifacts, save_artifacts
from agent_adoption.webfetch import html_to_markdown

URL = "https://shop.example.com/p/1"
FULL = WebFetchConfig(mode=ExtractionMode.FULL)


def fact(key: str, value: str, *, from_image: bool = False) -> Fact:
    return Fact(
        key=key,
        label=key,
        value=value,
        category=FactCategory.SPEC,
        question=f"{key}?",
        from_image=from_image,
    )


def truth(*facts: Fact) -> GroundTruth:
    return GroundTruth(url=URL, facts=facts)


class PageBuilder:
    """Writes a snapshot directory the way the collector does, from small HTML strings."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def build(
        self,
        raw_html: str | None,
        rendered_text: str | None,
        *,
        config: WebFetchConfig = FULL,
        blocked: bool = False,
        status_code: int = 200,
    ) -> tuple[Path, PageSnapshot]:
        directory = self.root / f"page{len(list(self.root.iterdir()))}"
        converted = html_to_markdown(raw_html, config) if raw_html is not None else None
        saved = save_artifacts(
            directory,
            Artifacts(
                raw_html=raw_html,
                rendered_text=rendered_text,
                markdown=converted.markdown if converted else None,
            ),
        )
        snapshot = PageSnapshot(
            snapshot_id=directory.name,
            url=URL,
            collected_at=datetime(2026, 10, 8, tzinfo=UTC),
            raw=RawFetchResult(
                requested_url=URL,
                final_url=URL,
                profile="chatgpt-user",
                user_agent="ua",
                status_code=status_code,
                blocked=blocked,
                html_file=saved.raw_html,
            ),
            rendered=RenderResult(
                text_file=saved.rendered_text, text_chars=len(rendered_text or "")
            ),
            webfetch=WebFetchView(
                mode=config.mode,
                used_mode=converted.used_mode if converted else config.mode,
                original_chars=converted.original_chars if converted else 0,
                output_chars=len(converted.markdown) if converted else 0,
                truncated=converted.truncated if converted else False,
                max_chars=config.max_chars,
                markdown_file=saved.markdown,
            ),
        )
        return directory, snapshot


@pytest.fixture
def pages(tmp_path: Path) -> PageBuilder:
    return PageBuilder(tmp_path)
