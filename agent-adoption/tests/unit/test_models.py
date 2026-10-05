import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from agent_adoption.models import (
    SCHEMA_VERSION,
    AdoptionReport,
    AnalysisResult,
    ExtractionMode,
    PageSnapshot,
    RawFetchResult,
    RenderResult,
    WebFetchView,
    analysis_json_schema,
)

SCHEMA_FILE = Path(__file__).parents[2] / "schema" / "analysis_result.schema.json"


def make_snapshot() -> PageSnapshot:
    return PageSnapshot(
        snapshot_id="shop.example.com-abc1234567/20261005T000000Z",
        url="https://shop.example.com/goods/1",
        collected_at=datetime(2026, 10, 5, tzinfo=UTC),
        raw=RawFetchResult(
            requested_url="https://shop.example.com/goods/1",
            final_url="https://shop.example.com/goods/1",
            profile="chatgpt-user",
            user_agent="ChatGPT-User/1.0",
            status_code=200,
            content_type="text/html",
            elapsed_ms=120,
            body_bytes=5120,
            html_file="raw.html",
        ),
        rendered=RenderResult(
            final_url="https://shop.example.com/goods/1",
            title="상품",
            status_code=200,
            text_chars=900,
            html_file="rendered.html",
            screenshot_file="screenshot.jpg",
        ),
        webfetch=WebFetchView(
            mode=ExtractionMode.MAIN_CONTENT,
            used_mode=ExtractionMode.MAIN_CONTENT,
            original_chars=800,
            output_chars=800,
            truncated=False,
            max_chars=30000,
            markdown_file="webfetch.md",
        ),
    )


class TestHasAgentView:
    """Only a clean fetch of the real page is measurement input; the rest is diagnosis."""

    def test_clean_fetch_is_an_agent_view(self) -> None:
        assert make_snapshot().has_agent_view is True

    @pytest.mark.parametrize(
        "raw_update",
        [
            {"blocked": True, "block_reason": "봇 차단 챌린지 페이지"},
            {"status_code": 404, "error": "HTTP 404 오류 응답"},
            {"error": "본문이 max_bytes(10)를 넘어 잘렸습니다"},
        ],
    )
    def test_blocked_error_or_truncated_fetch_is_not(self, raw_update: dict[str, object]) -> None:
        snapshot = make_snapshot()
        raw = snapshot.raw.model_copy(update=raw_update)
        assert snapshot.model_copy(update={"raw": raw}).has_agent_view is False

    def test_failed_or_missing_conversion_is_not(self) -> None:
        snapshot = make_snapshot()
        assert snapshot.webfetch is not None
        failed = snapshot.webfetch.model_copy(update={"error": "마크다운 변환 실패"})
        assert snapshot.model_copy(update={"webfetch": failed}).has_agent_view is False
        assert snapshot.model_copy(update={"webfetch": None}).has_agent_view is False


def test_snapshot_round_trips_through_json() -> None:
    snapshot = make_snapshot()
    restored = PageSnapshot.model_validate_json(snapshot.model_dump_json())
    assert restored == snapshot
    assert restored.schema_version == SCHEMA_VERSION


def test_models_are_immutable() -> None:
    snapshot = make_snapshot()
    with pytest.raises(ValidationError):
        snapshot.url = "https://other.example.com"  # type: ignore[misc]


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        RenderResult.model_validate({"title": "x", "unexpected": 1})


def test_analysis_result_needs_only_a_snapshot_for_now() -> None:
    result = AnalysisResult(
        run_id="run-1",
        url="https://shop.example.com/goods/1",
        created_at=datetime(2026, 10, 5, tzinfo=UTC),
        snapshot=make_snapshot(),
    )
    assert result.static_check is None
    assert result.baseline is None


def test_rates_must_be_probabilities() -> None:
    with pytest.raises(ValidationError):
        AdoptionReport(
            model="m",
            query="q",
            trials=10,
            selected=3,
            visited=5,
            adoption_rate=1.5,
            visit_rate=0.5,
        )


def test_committed_json_schema_matches_models() -> None:
    """The schema file is the contract for the frontend; regenerate it when models change.

    Regenerate with: uv run agent-adoption schema > schema/analysis_result.schema.json
    """
    committed = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    assert committed == analysis_json_schema()
