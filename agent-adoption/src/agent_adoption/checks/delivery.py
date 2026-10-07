"""Page-level findings for web fetch stages 1-4: blocked, JavaScript, conversion, length.

These need no ground truth: they compare how much text survives each stage.
Character counts ignore whitespace, since raw HTML text and rendered text are laid
out differently. Thresholds are v0, set before looking at the evaluation set.
"""

from agent_adoption.checks import recommendations as rec
from agent_adoption.checks.page_texts import PageTexts
from agent_adoption.models import PageSnapshot, Severity, Stage, StaticFinding, TextMetrics

# Below this much rendered text the page is too small to judge (error page, empty shell).
MIN_TEXT_CHARS = 500
JS_RATIO_CRITICAL = 0.2  # raw HTML shows under 20% of the rendered text
JS_RATIO_WARNING = 0.5
CONVERSION_RATIO_WARNING = 0.5  # conversion keeps under half of the raw visible text
_ACCESS_DENIED_STATUSES = frozenset({401, 403, 429})
_FIRST_ERROR_STATUS = 400


def text_metrics(texts: PageTexts) -> TextMetrics | None:
    if not texts.agent_got_page:
        return None
    return TextMetrics(
        rendered_text_chars=None if texts.rendered_text is None else _chars(texts.rendered_text),
        raw_text_chars=_chars(texts.raw_text),
        converted_chars=_chars(texts.converted_text),
        webfetch_chars=_chars(texts.webfetch_text),
    )


def delivery_findings(
    snapshot: PageSnapshot, texts: PageTexts, metrics: TextMetrics | None
) -> tuple[StaticFinding, ...]:
    if metrics is None:
        return (_blocked(snapshot),)
    candidates = (_javascript(metrics), *_conversion(snapshot, metrics), _truncation(snapshot))
    return tuple(finding for finding in candidates if finding is not None)


def _blocked(snapshot: PageSnapshot) -> StaticFinding:
    raw = snapshot.raw
    conversion_error = snapshot.webfetch.error if snapshot.webfetch else None
    reason = raw.block_reason or raw.error or conversion_error or "원본 HTML을 받지 못함"
    refused = raw.blocked or raw.status_code in _ACCESS_DENIED_STATUSES
    opens = _opens_in_browser(snapshot)
    evidence = f"{reason} · 브라우저로는 열림" if opens else reason
    if refused:
        message = "AI 에이전트의 요청이 거부되어 에이전트는 이 페이지를 전혀 읽지 못합니다."
    elif raw.error is None and conversion_error is not None:
        message = "원본 HTML은 받았지만 마크다운 변환에 실패해 에이전트가 읽을 내용이 없습니다."
    else:
        message = "에이전트가 상품 페이지 HTML을 받지 못했습니다."
    return StaticFinding(
        code="blocked",
        stage=Stage.BLOCKED,
        severity=Severity.CRITICAL,
        message=message,
        evidence=evidence,
        recommendation=rec.BLOCKED_AI_ONLY if refused and opens else rec.BLOCKED,
    )


def _opens_in_browser(snapshot: PageSnapshot) -> bool:
    rendered = snapshot.rendered
    return (
        rendered is not None
        and rendered.error is None
        and (rendered.status_code or 0) < _FIRST_ERROR_STATUS
        and rendered.text_chars >= MIN_TEXT_CHARS
    )


def _javascript(metrics: TextMetrics) -> StaticFinding | None:
    rendered = metrics.rendered_text_chars
    if rendered is None or rendered < MIN_TEXT_CHARS:
        return None
    ratio = metrics.raw_text_chars / rendered
    if ratio >= JS_RATIO_WARNING:
        return None
    return StaticFinding(
        code="js_dependent",
        stage=Stage.JS_DEPENDENT,
        severity=Severity.CRITICAL if ratio < JS_RATIO_CRITICAL else Severity.WARNING,
        message=f"원본 HTML에 보이는 글자가 렌더링 화면의 {ratio:.0%}뿐입니다. "
        "나머지는 JavaScript가 그려서 에이전트에게 보이지 않습니다.",
        evidence=f"원본 {metrics.raw_text_chars:,}자 / 렌더링 {rendered:,}자 (공백 제외)",
        recommendation=rec.JS_DEPENDENT,
    )


def _conversion(snapshot: PageSnapshot, metrics: TextMetrics) -> tuple[StaticFinding | None, ...]:
    webfetch = snapshot.webfetch
    fallback = None
    if webfetch is not None and webfetch.used_mode is not webfetch.mode:
        fallback = StaticFinding(
            code="extraction_fallback",
            stage=Stage.LOST_IN_CONVERSION,
            severity=Severity.INFO,
            message=f"본문 추출({webfetch.mode.value}) 결과가 너무 짧아 "
            f"{webfetch.used_mode.value} 변환으로 대체했습니다.",
        )
    raw = metrics.raw_text_chars
    if raw < MIN_TEXT_CHARS or metrics.converted_chars / raw >= CONVERSION_RATIO_WARNING:
        return (fallback,)
    loss = StaticFinding(
        code="conversion_loss",
        stage=Stage.LOST_IN_CONVERSION,
        severity=Severity.WARNING,
        message=f"마크다운 변환 후 원본 텍스트의 {metrics.converted_chars / raw:.0%}만 남습니다.",
        evidence=f"원본 {raw:,}자 → 변환 {metrics.converted_chars:,}자 (공백 제외)",
        recommendation=rec.CONVERSION_LOSS,
    )
    return (fallback, loss)


def _truncation(snapshot: PageSnapshot) -> StaticFinding | None:
    webfetch = snapshot.webfetch
    if webfetch is None or not webfetch.truncated:
        return None
    kept = webfetch.max_chars / webfetch.original_chars
    return StaticFinding(
        code="truncated",
        stage=Stage.TRUNCATED,
        severity=Severity.WARNING,
        message=f"변환 결과 {webfetch.original_chars:,}자 중 앞 {webfetch.max_chars:,}자"
        f"({kept:.0%})만 에이전트에게 전달됩니다.",
        recommendation=rec.TRUNCATED,
    )


def _chars(text: str) -> int:
    return sum(not character.isspace() for character in text)
