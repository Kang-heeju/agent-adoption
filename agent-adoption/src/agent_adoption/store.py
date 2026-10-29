"""Snapshot directory layout on disk.

    <out_dir>/<host>-<hash>/<UTC timestamp>/
        raw.html  rendered.html  rendered.txt  screenshot.jpg  webfetch.md
        robots.txt  llms.txt  snapshot.json
        static_check.json  accuracy.json  adoption.json  analysis.json   (results)

Ground truth is kept apart, one `<snapshot key>.json` per URL in a truth directory,
so it survives re-collection and can be reviewed and committed (plan rule 4).
Search queries follow the same layout in a queries directory. Frozen search
results live under `<arenas>/<snapshot key>/<query hash>/arena.json`, with the
competitors' snapshots in `pages/` next to it.

Collected pages are third-party content: `data/` is gitignored and never committed.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from agent_adoption.models import GroundTruth, PageSnapshot, QuerySet
from agent_adoption.urls import snapshot_key

RAW_HTML_FILE = "raw.html"
RENDERED_HTML_FILE = "rendered.html"
RENDERED_TEXT_FILE = "rendered.txt"
SCREENSHOT_FILE = "screenshot.jpg"
WEBFETCH_FILE = "webfetch.md"
ROBOTS_FILE = "robots.txt"
LLMS_FILE = "llms.txt"
SNAPSHOT_FILE = "snapshot.json"
DEFAULT_TRUTH_DIR = Path("data/truth")
DEFAULT_QUERIES_DIR = Path("data/queries")
DEFAULT_ARENAS_DIR = Path("data/arenas")
STATIC_CHECK_FILE = "static_check.json"
ACCURACY_FILE = "accuracy.json"
ANALYSIS_FILE = "analysis.json"
ADOPTION_FILE = "adoption.json"
ARENA_FILE = "arena.json"
_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%SZ"


@dataclass(frozen=True)
class Artifacts:
    raw_html: str | None = None
    rendered_html: str | None = None
    rendered_text: str | None = None
    screenshot: bytes | None = None
    markdown: str | None = None
    robots_txt: str | None = None
    llms_txt: str | None = None


@dataclass(frozen=True)
class SavedFiles:
    """File names (relative to the snapshot directory) of what was written."""

    raw_html: str | None
    rendered_html: str | None
    rendered_text: str | None
    screenshot: str | None
    markdown: str | None
    robots_txt: str | None = None
    llms_txt: str | None = None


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
        robots_txt=_write_text(directory, ROBOTS_FILE, artifacts.robots_txt),
        llms_txt=_write_text(directory, LLMS_FILE, artifacts.llms_txt),
    )


def save_snapshot(directory: Path, snapshot: PageSnapshot) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / SNAPSHOT_FILE
    path.write_text(snapshot.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_snapshot(directory: Path) -> PageSnapshot:
    text = (directory / SNAPSHOT_FILE).read_text(encoding="utf-8")
    return PageSnapshot.model_validate_json(text)


def artifact_file(directory: Path, name: str | None) -> Path | None:
    """Path of a file named in snapshot.json, refusing names that leave the directory.

    Snapshot files are plain names written by the collector; anything else (a path,
    `..`, a symlink) means the snapshot was edited and must not be read or sent on.
    """
    if name is None:
        return None
    if name in ("", ".", "..") or Path(name).name != name or "\\" in name:
        raise ValueError(f"스냅샷의 파일 이름이 올바르지 않습니다: {name!r}")
    path = directory / name
    if path.is_symlink():
        raise ValueError(f"스냅샷 파일이 심볼릭 링크입니다: {path}")
    return path


def save_model(directory: Path, name: str, model: BaseModel) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(model.model_dump_json(indent=2), encoding="utf-8")
    return path


def find_snapshot_dirs(path: Path) -> list[Path]:
    """Snapshot directories under `path`, the latest one per URL.

    `path` may be a snapshot directory, a URL directory (its timestamped
    snapshots), or a root holding URL directories.
    """
    if (path / SNAPSHOT_FILE).is_file():
        return [path]
    if not path.is_dir():
        return []
    children = sorted(child for child in path.iterdir() if child.is_dir())
    snapshots = [child for child in children if (child / SNAPSHOT_FILE).is_file()]
    if snapshots:  # a URL directory; timestamps (and -2 suffixes) sort chronologically
        return [snapshots[-1]]
    return [found for child in children for found in find_snapshot_dirs(child)]


def truth_path(truth_dir: Path, url: str) -> Path:
    return truth_dir / f"{snapshot_key(url)}.json"


def find_queries(url: str, queries_dir: Path) -> QuerySet | None:
    """Search queries for a URL (`<snapshot key>.json` in `queries_dir`), None if none yet."""
    path = truth_path(queries_dir, url)
    if not path.is_file():
        return None
    return QuerySet.model_validate_json(path.read_text(encoding="utf-8"))


def find_truth(snapshot: PageSnapshot, source: Path) -> GroundTruth | None:
    """Ground truth for a snapshot from `source`: a truth file, or a directory of
    `<snapshot key>.json` files. None if there is none yet."""
    candidate = truth_path(source, snapshot.url) if source.is_dir() else source
    if not candidate.is_file():
        return None
    return GroundTruth.model_validate_json(candidate.read_text(encoding="utf-8"))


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
