from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_adoption.cli_output import describe_snapshot, print_result
from agent_adoption.collector import CollectedPage, CollectResult
from agent_adoption.models import (
    ExtractionMode,
    PageSnapshot,
    RawFetchResult,
    RenderResult,
    SiteFile,
    WebFetchView,
)

RAW_OK = RawFetchResult(
    requested_url="https://shop.example.com/1",
    profile="chatgpt-user",
    user_agent="ua",
    status_code=200,
    elapsed_ms=1234,
    body_bytes=56789,
)


def snapshot(**fields: object) -> PageSnapshot:
    base: dict[str, object] = {
        "snapshot_id": "k/t",
        "url": "https://shop.example.com/1",
        "collected_at": datetime(2026, 10, 5, tzinfo=UTC),
        "raw": RAW_OK,
    }
    return PageSnapshot.model_validate({**base, **fields})


def test_describes_a_successful_collection() -> None:
    lines = describe_snapshot(
        snapshot(
            rendered=RenderResult(status_code=200, text_chars=4321, screenshot_file="s.jpg"),
            webfetch=WebFetchView(
                mode=ExtractionMode.MAIN_CONTENT,
                used_mode=ExtractionMode.FULL,
                original_chars=90000,
                output_chars=30000,
                truncated=True,
                max_chars=30000,
            ),
        )
    )
    assert lines[0] == "원본 HTML  : HTTP 200 · 56,789 bytes · 1,234ms · UA chatgpt-user"
    assert lines[1] == "렌더링     : HTTP 200 · 화면 텍스트 4,321자 · 스크린샷 저장"
    assert lines[2] == "web fetch  : 전체 변환 · 마크다운 30,000자 · 30,000자 제한으로 잘림"


def test_describes_blocks_and_errors() -> None:
    raw = RAW_OK.model_copy(
        update={"status_code": 403, "blocked": True, "block_reason": "접근 거부 응답 (HTTP 403)"}
    )
    lines = describe_snapshot(
        snapshot(
            raw=raw,
            rendered=RenderResult(error="렌더링 실패: timeout"),
            webfetch=WebFetchView(
                mode=ExtractionMode.MAIN_CONTENT,
                used_mode=ExtractionMode.MAIN_CONTENT,
                original_chars=0,
                output_chars=0,
                truncated=False,
                max_chars=30000,
                error="원본 HTML을 받지 못했습니다.",
            ),
        )
    )
    assert "차단 의심: 접근 거부 응답 (HTTP 403)" in lines[0]
    assert "오류: 렌더링 실패: timeout" in lines[1]
    assert lines[2] == "web fetch  : 오류: 원본 HTML을 받지 못했습니다."


def test_describes_a_request_that_never_got_a_response() -> None:
    raw = RAW_OK.model_copy(
        update={"status_code": None, "elapsed_ms": None, "body_bytes": 0, "error": "시간 초과"}
    )
    (line,) = describe_snapshot(snapshot(raw=raw))
    assert line == "원본 HTML  : 응답 없음 · 0 bytes · UA chatgpt-user · 오류: 시간 초과"


def test_print_result_shows_failures_and_saved_location(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    print_result(1, 2, CollectResult(url="ftp://x", error="http 또는 https만"))
    page = CollectedPage(snapshot=snapshot(), directory=tmp_path)
    print_result(2, 2, CollectResult(url="https://shop.example.com/1", page=page))
    output = capsys.readouterr().out
    assert "[1/2] ftp://x" in output
    assert "실패       : http 또는 https만" in output
    assert f"저장 위치  : {tmp_path}" in output


def test_flags_web_fetch_output_that_is_not_measurement_input() -> None:
    raw = RAW_OK.model_copy(update={"blocked": True, "block_reason": "봇 차단 챌린지 페이지"})
    view = WebFetchView(
        mode=ExtractionMode.MAIN_CONTENT,
        used_mode=ExtractionMode.MAIN_CONTENT,
        original_chars=120,
        output_chars=120,
        truncated=False,
        max_chars=30000,
    )
    lines = describe_snapshot(snapshot(raw=raw, webfetch=view))
    assert lines[-1].endswith("측정 제외 (차단·오류 응답)")


def test_describes_site_files() -> None:
    lines = describe_snapshot(
        snapshot(
            robots_txt=SiteFile(url="https://shop.example.com/robots.txt", found=True),
            llms_txt=SiteFile(url="https://shop.example.com/llms.txt", error="HTTP 403 응답"),
        )
    )
    assert lines[-1] == "사이트 파일: robots.txt 있음 · llms.txt 받지 못함 (HTTP 403 응답)"


def test_older_snapshots_without_site_files_print_no_site_file_line() -> None:
    assert not any(line.startswith("사이트 파일") for line in describe_snapshot(snapshot()))
