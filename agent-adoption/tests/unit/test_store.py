import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from agent_adoption.models import PageSnapshot, RawFetchResult
from agent_adoption.store import (
    Artifacts,
    claim_dir,
    load_snapshot,
    save_artifacts,
    save_snapshot,
    snapshot_dir,
)


def test_snapshot_dir_groups_by_url_then_timestamp(tmp_path: Path) -> None:
    when = datetime(2026, 10, 5, 9, 30, 0, tzinfo=UTC)
    directory = snapshot_dir(tmp_path, "https://shop.example.com/goods/1", when)
    assert directory.parent.parent == tmp_path
    assert directory.parent.name.startswith("shop.example.com-")
    assert directory.name == "20261005T093000Z"


def test_save_artifacts_writes_only_what_exists(tmp_path: Path) -> None:
    saved = save_artifacts(
        tmp_path,
        Artifacts(raw_html="<html>원본</html>", markdown="# 제목", screenshot=b"\xff\xd8jpeg"),
    )
    assert saved.raw_html == "raw.html"
    assert saved.markdown == "webfetch.md"
    assert saved.screenshot == "screenshot.jpg"
    assert saved.rendered_html is None
    assert saved.rendered_text is None
    assert (tmp_path / "raw.html").read_text(encoding="utf-8") == "<html>원본</html>"
    assert (tmp_path / "screenshot.jpg").read_bytes() == b"\xff\xd8jpeg"
    assert not (tmp_path / "rendered.html").exists()


def test_snapshot_json_round_trips(tmp_path: Path) -> None:
    snapshot = PageSnapshot(
        snapshot_id="key/20261005T093000Z",
        url="https://shop.example.com/goods/1",
        collected_at=datetime(2026, 10, 5, tzinfo=UTC),
        raw=RawFetchResult(
            requested_url="https://shop.example.com/goods/1",
            profile="chatgpt-user",
            user_agent="ua",
            error="시간 초과",
        ),
    )
    save_snapshot(tmp_path, snapshot)
    assert load_snapshot(tmp_path) == snapshot


def test_claim_dir_never_reuses_an_earlier_collection(tmp_path: Path) -> None:
    first = tmp_path / "host-abc" / "20261005T093000Z"
    assert claim_dir(first) == first and first.is_dir()
    assert claim_dir(first).name == "20261005T093000Z-2"
    assert claim_dir(first).name == "20261005T093000Z-3"


def test_concurrent_claims_get_distinct_directories(tmp_path: Path) -> None:
    """Two runs finishing the same URL in the same second must not share files."""
    target = tmp_path / "host-abc" / "20261005T093000Z"
    workers = 16
    start = threading.Barrier(workers)

    def claim(_: int) -> Path:
        start.wait()
        return claim_dir(target)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        claimed = list(pool.map(claim, range(workers)))
    assert len(set(claimed)) == workers
