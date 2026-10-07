"""Human-readable per-URL summary printed by `agent-adoption collect`."""

from agent_adoption.collector import CollectResult
from agent_adoption.models import (
    ExtractionMode,
    PageSnapshot,
    RawFetchResult,
    RenderResult,
    SiteFile,
    WebFetchView,
)

_MODE_LABELS = {ExtractionMode.MAIN_CONTENT: "본문 추출", ExtractionMode.FULL: "전체 변환"}


def print_result(index: int, total: int, result: CollectResult) -> None:
    print(f"\n[{index}/{total}] {result.url}")
    if result.page is None:
        print(f"  실패       : {result.error}")
        return
    for line in describe_snapshot(result.page.snapshot):
        print(f"  {line}")
    print(f"  저장 위치  : {result.page.directory}")


def describe_snapshot(snapshot: PageSnapshot) -> list[str]:
    lines = [f"원본 HTML  : {_describe_raw(snapshot.raw)}"]
    if snapshot.rendered is not None:
        lines.append(f"렌더링     : {_describe_rendered(snapshot.rendered)}")
    if snapshot.webfetch is not None:
        view = _describe_webfetch(snapshot.webfetch, snapshot.has_agent_view)
        lines.append(f"web fetch  : {view}")
    site_files = [
        _describe_site_file(name, site_file)
        for name, site_file in (
            ("robots.txt", snapshot.robots_txt),
            ("llms.txt", snapshot.llms_txt),
        )
        if site_file is not None
    ]
    if site_files:
        lines.append(f"사이트 파일: {' · '.join(site_files)}")
    return lines


def _describe_site_file(name: str, site_file: SiteFile) -> str:
    if site_file.error:
        return f"{name} 받지 못함 ({site_file.error})"
    return f"{name} {'있음' if site_file.found else '없음'}"


def _describe_raw(raw: RawFetchResult) -> str:
    parts = [
        f"HTTP {raw.status_code}" if raw.status_code is not None else "응답 없음",
        f"{raw.body_bytes:,} bytes",
        f"{raw.elapsed_ms:,}ms" if raw.elapsed_ms is not None else None,
        f"UA {raw.profile}",
        f"차단 의심: {raw.block_reason}" if raw.blocked else None,
        f"오류: {raw.error}" if raw.error else None,
    ]
    return " · ".join(part for part in parts if part)


def _describe_rendered(rendered: RenderResult) -> str:
    parts = [
        f"HTTP {rendered.status_code}" if rendered.status_code is not None else None,
        f"화면 텍스트 {rendered.text_chars:,}자",
        "스크린샷 저장" if rendered.screenshot_file else None,
        f"오류: {rendered.error}" if rendered.error else None,
    ]
    return " · ".join(part for part in parts if part)


def _describe_webfetch(view: WebFetchView, is_agent_view: bool) -> str:
    if view.error:
        return f"오류: {view.error}"
    parts = [
        _MODE_LABELS[view.used_mode],
        f"마크다운 {view.output_chars:,}자",
        f"{view.max_chars:,}자 제한으로 잘림" if view.truncated else None,
        None if is_agent_view else "측정 제외 (차단·오류 응답)",
    ]
    return " · ".join(part for part in parts if part)
