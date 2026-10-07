import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_adoption.models import GroundTruth, PageSnapshot, RawFetchResult
from agent_adoption.store import (
    Artifacts,
    artifact_file,
    claim_dir,
    find_snapshot_dirs,
    find_truth,
    load_snapshot,
    save_artifacts,
    save_model,
    save_snapshot,
    snapshot_dir,
    truth_path,
)
from agent_adoption.urls import snapshot_key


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


def _write_snapshot(directory: Path, url: str = "https://shop.example.com/goods/1") -> Path:
    directory.mkdir(parents=True)
    raw = RawFetchResult(requested_url=url, profile="chatgpt-user", user_agent="ua")
    snapshot = PageSnapshot(
        snapshot_id=directory.name, url=url, collected_at=datetime(2026, 10, 8, tzinfo=UTC), raw=raw
    )
    save_snapshot(directory, snapshot)
    return directory


class TestFindSnapshotDirs:
    def test_a_snapshot_directory_is_itself(self, tmp_path: Path) -> None:
        directory = _write_snapshot(tmp_path / "a" / "20261008T000000Z")
        assert find_snapshot_dirs(directory) == [directory]

    def test_a_url_directory_gives_its_latest_snapshot(self, tmp_path: Path) -> None:
        _write_snapshot(tmp_path / "a" / "20261007T000000Z")
        _write_snapshot(tmp_path / "a" / "20261008T000000Z")
        latest = _write_snapshot(tmp_path / "a" / "20261008T000000Z-2")
        assert find_snapshot_dirs(tmp_path / "a") == [latest]

    def test_a_root_gives_the_latest_snapshot_of_every_url(self, tmp_path: Path) -> None:
        _write_snapshot(tmp_path / "a" / "20261007T000000Z")
        a = _write_snapshot(tmp_path / "a" / "20261008T000000Z")
        b = _write_snapshot(tmp_path / "b" / "20261001T000000Z")
        (tmp_path / "empty").mkdir()
        assert find_snapshot_dirs(tmp_path) == [a, b]

    def test_nested_roots_keep_every_url(self, tmp_path: Path) -> None:
        a = _write_snapshot(tmp_path / "snapshots" / "a" / "20261008T000000Z")
        b = _write_snapshot(tmp_path / "snapshots" / "b" / "20261008T000000Z")
        c = _write_snapshot(tmp_path / "candidates" / "c" / "20261008T000000Z")
        assert find_snapshot_dirs(tmp_path) == [c, a, b]

    def test_missing_path_has_no_snapshots(self, tmp_path: Path) -> None:
        assert find_snapshot_dirs(tmp_path / "nope") == []


class TestFindTruth:
    URL = "https://shop.example.com/goods/1"

    def truth(self) -> GroundTruth:
        return GroundTruth(url=self.URL, extractor_model="m")

    def test_reads_an_explicit_file(self, tmp_path: Path) -> None:
        path = save_model(tmp_path, "mine.json", self.truth())
        snapshot = load_snapshot(_write_snapshot(tmp_path / "s"))
        assert find_truth(snapshot, path) == self.truth()

    def test_looks_up_a_directory_by_snapshot_key(self, tmp_path: Path) -> None:
        path = truth_path(tmp_path / "truths", self.URL)
        assert path.name == f"{snapshot_key(self.URL)}.json"
        save_model(path.parent, path.name, self.truth())
        snapshot = load_snapshot(_write_snapshot(tmp_path / "s"))
        assert find_truth(snapshot, tmp_path / "truths") == self.truth()

    def test_missing_truth_is_none(self, tmp_path: Path) -> None:
        snapshot = load_snapshot(_write_snapshot(tmp_path / "s"))
        assert find_truth(snapshot, tmp_path / "s") is None
        assert find_truth(snapshot, tmp_path / "nope.json") is None


class TestArtifactFile:
    def test_plain_names_resolve_inside_the_snapshot(self, tmp_path: Path) -> None:
        assert artifact_file(tmp_path, "webfetch.md") == tmp_path / "webfetch.md"
        assert artifact_file(tmp_path, None) is None

    @pytest.mark.parametrize("name", ["../secret.txt", "/etc/passwd", "a/b.md", "..", ""])
    def test_names_that_leave_the_snapshot_are_rejected(self, tmp_path: Path, name: str) -> None:
        with pytest.raises(ValueError, match="파일 이름"):
            artifact_file(tmp_path, name)

    def test_symlinks_are_rejected(self, tmp_path: Path) -> None:
        (tmp_path / "secret.txt").write_text("x", encoding="utf-8")
        (tmp_path / "s").mkdir()
        (tmp_path / "s" / "webfetch.md").symlink_to(tmp_path / "secret.txt")
        with pytest.raises(ValueError, match="링크"):
            artifact_file(tmp_path / "s", "webfetch.md")
