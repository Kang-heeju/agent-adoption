"""Build snapshot directories on disk, as the collector writes them, for unit tests."""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from agent_adoption.config import WebFetchConfig
from agent_adoption.models import (
    ExtractionMode,
    Fact,
    FactCategory,
    GroundTruth,
    PageSnapshot,
    RawFetchResult,
    RenderResult,
    SiteFile,
    WebFetchView,
)
from agent_adoption.store import Artifacts, save_artifacts, save_snapshot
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


@dataclass(frozen=True)
class SiteFiles:
    """robots.txt / llms.txt as collected: text when found, None when the site has none."""

    robots_txt: str | None = None
    llms_txt: str | None = None


class PageBuilder:
    """Writes a snapshot directory the way the collector does, from small HTML strings.

    Layout matches collection: <root>/page<N>/<timestamp>/, one URL directory per build.
    """

    def __init__(self, root: Path) -> None:
        self.root = root / "snapshots"
        self.root.mkdir()

    def build(
        self,
        raw_html: str | None,
        rendered_text: str | None,
        *,
        config: WebFetchConfig = FULL,
        blocked: bool = False,
        status_code: int = 200,
        raw_error: str | None = None,
        rendered_html: str | None = None,
        screenshot: bytes | None = None,
        site_files: SiteFiles | None = None,  # None: collected before site files existed
        url: str = URL,
        root: Path | None = None,  # default: this builder's snapshots directory
    ) -> tuple[Path, PageSnapshot]:
        base = root if root is not None else self.root
        base.mkdir(parents=True, exist_ok=True)
        page_number = len(list(base.iterdir()))
        directory = base / f"page{page_number}" / "20261008T000000Z"
        converted = html_to_markdown(raw_html, config) if raw_html is not None else None
        saved = save_artifacts(
            directory,
            Artifacts(
                raw_html=raw_html,
                rendered_html=rendered_html,
                rendered_text=rendered_text,
                screenshot=screenshot,
                markdown=converted.markdown if converted else None,
                robots_txt=site_files.robots_txt if site_files else None,
                llms_txt=site_files.llms_txt if site_files else None,
            ),
        )
        snapshot = PageSnapshot(
            snapshot_id=directory.name,
            url=url,
            collected_at=datetime(2026, 10, 8, tzinfo=UTC),
            raw=RawFetchResult(
                requested_url=url,
                final_url=url,
                profile="chatgpt-user",
                user_agent="ua",
                status_code=status_code,
                body_bytes=len(raw_html.encode("utf-8")) if raw_html else 0,
                blocked=blocked,
                block_reason="차단 페이지" if blocked else None,
                error=raw_error,
                html_file=saved.raw_html,
            ),
            rendered=None
            if rendered_text is None
            else RenderResult(
                status_code=200,
                html_file=saved.rendered_html,
                text_file=saved.rendered_text,
                screenshot_file=saved.screenshot,
                text_chars=len(rendered_text),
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
            robots_txt=_site_file("robots.txt", saved.robots_txt) if site_files else None,
            llms_txt=_site_file("llms.txt", saved.llms_txt) if site_files else None,
        )
        save_snapshot(directory, snapshot)
        return directory, snapshot


def _site_file(name: str, saved: str | None) -> SiteFile:
    return SiteFile(
        url=f"https://shop.example.com/{name}",
        status_code=200 if saved else 404,
        found=saved is not None,
        file=saved,
    )
