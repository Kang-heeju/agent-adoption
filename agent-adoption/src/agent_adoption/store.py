"""Snapshot directory layout on disk.

    <out_dir>/<host>-<hash>/<UTC timestamp>/
        raw.html  rendered.html  rendered.txt  screenshot.jpg  webfetch.md  snapshot.json

Collected pages are third-party content: `data/` is gitignored and never committed.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from agent_adoption.models import PageSnapshot
from agent_adoption.urls import snapshot_key

RAW_HTML_FILE = "raw.html"
RENDERED_HTML_FILE = "rendered.html"
RENDERED_TEXT_FILE = "rendered.txt"
SCREENSHOT_FILE = "screenshot.jpg"
WEBFETCH_FILE = "webfetch.md"
SNAPSHOT_FILE = "snapshot.json"
_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%SZ"


@dataclass(frozen=True)
class Artifacts:
    raw_html: str | None = None
    rendered_html: str | None = None
    rendered_text: str | None = None
    screenshot: bytes | None = None
    markdown: str | None = None


@dataclass(frozen=True)
class SavedFiles:
    """File names (relative to the snapshot directory) of what was written."""

    raw_html: str | None
    rendered_html: str | None
    rendered_text: str | None
    screenshot: str | None
    markdown: str | None


def snapshot_dir(out_dir: Path, url: str, collected_at: datetime) -> Path:
    timestamp = collected_at.astimezone(UTC).strftime(_TIMESTAMP_FORMAT)
    return out_dir / snapshot_key(url) / timestamp


def claim_dir(directory: Path) -> Path:
    """Create and return `directory`, or `directory-2`, `-3`... if already taken.

    `mkdir` without `exist_ok` is atomic, so two runs that finish the same URL in
    the same second can never end up writing into one directory.
    """
    directory.parent.mkdir(parents=True, exist_ok=True)
    candidate, suffix = directory, 2
    while True:
        try:
            candidate.mkdir()
        except FileExistsError:
            candidate = directory.with_name(f"{directory.name}-{suffix}")
            suffix += 1
        else:
            return candidate


def save_artifacts(directory: Path, artifacts: Artifacts) -> SavedFiles:
    directory.mkdir(parents=True, exist_ok=True)
    return SavedFiles(
        raw_html=_write_text(directory, RAW_HTML_FILE, artifacts.raw_html),
        rendered_html=_write_text(directory, RENDERED_HTML_FILE, artifacts.rendered_html),
        rendered_text=_write_text(directory, RENDERED_TEXT_FILE, artifacts.rendered_text),
        screenshot=_write_bytes(directory, SCREENSHOT_FILE, artifacts.screenshot),
        markdown=_write_text(directory, WEBFETCH_FILE, artifacts.markdown),
    )


def save_snapshot(directory: Path, snapshot: PageSnapshot) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / SNAPSHOT_FILE
    path.write_text(snapshot.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_snapshot(directory: Path) -> PageSnapshot:
    text = (directory / SNAPSHOT_FILE).read_text(encoding="utf-8")
    return PageSnapshot.model_validate_json(text)


def _write_text(directory: Path, name: str, content: str | None) -> str | None:
    if content is None:
        return None
    (directory / name).write_text(content, encoding="utf-8")
    return name


def _write_bytes(directory: Path, name: str, content: bytes | None) -> str | None:
    if content is None:
        return None
    (directory / name).write_bytes(content)
    return name
