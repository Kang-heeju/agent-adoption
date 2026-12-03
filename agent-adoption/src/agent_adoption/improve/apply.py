"""Make an improved copy of a snapshot: edit raw.html, rebuild the web fetch view.

The live site is never touched: the copy lives at `<snapshot>/improved/<variant>/`
with the original's rendered files and site files, an edited raw.html, a
webfetch.md rebuilt with the original's settings, and `improvement.json` (what
changed, what was skipped, the fact invariance check). Everything but the fix
stays identical, so remeasuring it is a fair before/after (plan rule 3).
"""

import shutil
from collections.abc import Collection
from pathlib import Path

from agent_adoption.checks.page_texts import load_page_texts
from agent_adoption.checks.report import run_static_check
from agent_adoption.config import ImproveConfig, WebFetchConfig
from agent_adoption.improve.explain import describe_findings
from agent_adoption.improve.fixes import apply_fixes
from agent_adoption.improve.invariance import check_invariance
from agent_adoption.improve.summary import quotable_facts, write_summary
from agent_adoption.measure.llm import LlmClient, LlmError
from agent_adoption.models import Fact, GroundTruth, LlmUsage, PageSnapshot
from agent_adoption.models.improve import FixType, Improvement, SkippedFix
from agent_adoption.store import (
    RAW_HTML_FILE,
    WEBFETCH_FILE,
    artifact_file,
    load_snapshot,
    save_model,
    save_snapshot,
)
from agent_adoption.webfetch import html_to_markdown

IMPROVED_DIR = "improved"
IMPROVEMENT_FILE = "improvement.json"
ALL_FIXES = "all"
NO_QUOTABLE_FACT = (
    "페이지의 글에서 확인되는 정답이 없어 요약 문장을 쓰지 않았습니다 "
    "(이미지에서 자동으로 읽은 값은 사람이 검수한 뒤에만 씁니다)."
)


def improved_dir(directory: Path, variant: str = ALL_FIXES) -> Path:
    return directory / IMPROVED_DIR / variant


def load_improvement(directory: Path, variant: str = ALL_FIXES) -> tuple[Path, Improvement]:
    """The improved copy of a snapshot; FileNotFoundError when `improve` has not run."""
    target = improved_dir(directory, variant)
    text = (target / IMPROVEMENT_FILE).read_text(encoding="utf-8")
    return target, Improvement.model_validate_json(text)


async def improve_snapshot(
    directory: Path,
    snapshot: PageSnapshot,
    truth: GroundTruth,
    *,
    wanted: Collection[FixType] = tuple(FixType),
    llm: LlmClient | None = None,
    config: ImproveConfig | None = None,
    variant: str = ALL_FIXES,
) -> tuple[Path, Improvement]:
    """Raises ValueError when the snapshot has no raw HTML to edit."""
    texts = load_page_texts(directory, snapshot)
    if texts.raw_html is None:
        raise ValueError("원본 HTML이 없어 개선 사본을 만들 수 없습니다.")
    report = run_static_check(directory, snapshot, truth)
    quotable = quotable_facts(truth, report.fact_locations)
    summary, summary_skip, usage = await _summary(
        texts.raw_html, texts.rendered_text, truth, quotable, wanted, llm, config or ImproveConfig()
    )
    result = apply_fixes(texts.raw_html, report, truth, wanted=wanted, summary=summary)
    invariance = check_invariance(
        texts.raw_html, result.html, rendered_text=texts.rendered_text, truth=truth
    )
    target = improved_dir(directory, variant)
    copy = _write_copy(directory, snapshot, target, result.html)
    improvement = Improvement(
        url=snapshot.url,
        source_snapshot=snapshot.snapshot_id,
        variant=variant,
        fixes=result.applied,
        skipped=(*result.skipped, *summary_skip),
        invariance=invariance,
        webfetch_chars_before=snapshot.webfetch.output_chars if snapshot.webfetch else 0,
        webfetch_chars_after=copy.webfetch.output_chars if copy.webfetch else 0,
        usage=usage,
    )
    save_model(target, IMPROVEMENT_FILE, improvement)
    return target, improvement


async def _summary(
    raw_html: str,
    rendered_text: str | None,
    truth: GroundTruth,
    quotable: tuple[Fact, ...],
    wanted: Collection[FixType],
    llm: LlmClient | None,
    config: ImproveConfig,
) -> tuple[str | None, tuple[SkippedFix, ...], LlmUsage | None]:
    if FixType.LLM_SUMMARY not in wanted:
        return None, (), None
    if llm is None:
        return None, (_skip("모델 없이 실행해 요약 문장을 만들지 않았습니다."),), None
    if not quotable:
        return None, (_skip(NO_QUOTABLE_FACT),), None
    try:
        text, failed, usage = await write_summary(
            truth, llm, config, raw_html=raw_html, rendered_text=rendered_text, facts=quotable
        )
    except LlmError as exc:
        return None, (_skip(f"요약 문장 생성 실패: {exc}"),), exc.usage
    if failed is not None:
        reason = f"사실 불변 검사 실패로 버림: {describe_findings(failed)}"
        return None, (_skip(reason),), usage
    return text, (() if text else (_skip("모델이 빈 요약을 돌려줬습니다."),)), usage


def _skip(reason: str) -> SkippedFix:
    return SkippedFix(fix_type=FixType.LLM_SUMMARY, reason=reason)


def _write_copy(directory: Path, snapshot: PageSnapshot, target: Path, html: str) -> PageSnapshot:
    if target.exists():
        shutil.rmtree(target)  # a previous copy of this variant; the original is untouched
    target.mkdir(parents=True)
    _copy_files(directory, snapshot, target)
    (target / RAW_HTML_FILE).write_text(html, encoding="utf-8")
    webfetch = snapshot.webfetch
    if webfetch is not None and webfetch.error is None:
        settings = WebFetchConfig(mode=webfetch.mode, max_chars=webfetch.max_chars)
        converted = html_to_markdown(html, settings, url=snapshot.raw.final_url)
        (target / WEBFETCH_FILE).write_text(converted.markdown, encoding="utf-8")
        webfetch = webfetch.updated(
            used_mode=converted.used_mode,
            original_chars=converted.original_chars,
            output_chars=len(converted.markdown),
            truncated=converted.truncated,
            markdown_file=WEBFETCH_FILE,
        )
    copy = snapshot.updated(
        snapshot_id=f"{snapshot.snapshot_id}/{IMPROVED_DIR}/{target.name}",
        raw=snapshot.raw.updated(html_file=RAW_HTML_FILE, body_bytes=len(html.encode("utf-8"))),
        webfetch=webfetch,
    )
    save_snapshot(target, copy)
    return load_snapshot(target)


def _copy_files(directory: Path, snapshot: PageSnapshot, target: Path) -> None:
    rendered = snapshot.rendered
    names = (
        rendered.html_file if rendered else None,
        rendered.text_file if rendered else None,
        rendered.screenshot_file if rendered else None,
        snapshot.robots_txt.file if snapshot.robots_txt else None,
        snapshot.llms_txt.file if snapshot.llms_txt else None,
    )
    for name in names:
        source = artifact_file(directory, name)
        if source is not None and source.is_file():
            shutil.copy2(source, target / source.name)
