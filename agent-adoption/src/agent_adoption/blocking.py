"""Decide whether a response means "this site refused the agent".

Strong signals decide alone: refusal status codes and bot-mitigation headers.
Weak signals (challenge-page titles, challenge script markers) only count on a
thin page, i.e. one with little visible text. Challenge pages are thin however
much inline CSS/JS they carry, while a product page can embed a captcha widget
or be titled "Just a Moment 사진집" and still be a normal page.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass

_REFUSAL_STATUS = frozenset({401, 403, 407, 429, 451})
_CHALLENGE_TITLES = (
    "just a moment",
    "attention required",
    "access denied",
    "pardon our interruption",
    "are you a robot",
    "robot check",
    "보안 확인",
    "접근이 차단",
    "자동입력 방지",
)
# Challenge-only markers. Not `/cdn-cgi/challenge-platform/scripts/`, which
# Cloudflare also injects into normal pages for bot detection.
_CHALLENGE_BODY_MARKERS = (
    "_cf_chl_opt",
    "/cdn-cgi/challenge-platform/h/",
    "_incapsula_resource",
    "px-captcha",
    "captcha-delivery",
)
_THIN_PAGE_VISIBLE_CHARS = 1_000
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_INVISIBLE = re.compile(
    r"<(script|style|noscript|template|title)\b.*?</\1\s*>", re.IGNORECASE | re.DOTALL
)
_TAG = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class BlockVerdict:
    blocked: bool
    reason: str | None = None


_NOT_BLOCKED = BlockVerdict(blocked=False)


def detect_block(status_code: int, headers: Mapping[str, str], body: str) -> BlockVerdict:
    if status_code in _REFUSAL_STATUS:
        return BlockVerdict(True, f"접근 거부 응답 (HTTP {status_code})")
    lowered_headers = {key.lower(): value.lower() for key, value in headers.items()}
    if lowered_headers.get("cf-mitigated") == "challenge":
        return BlockVerdict(True, "봇 차단 챌린지 (cf-mitigated 헤더)")
    if _visible_chars(body) >= _THIN_PAGE_VISIBLE_CHARS:
        return _NOT_BLOCKED
    title = _page_title(body)
    if any(marker in title for marker in _CHALLENGE_TITLES):
        return BlockVerdict(True, f"봇 차단 챌린지 페이지 (제목: {title[:60]})")
    lowered_body = body.lower()
    marker = next((m for m in _CHALLENGE_BODY_MARKERS if m in lowered_body), None)
    if marker is not None:
        return BlockVerdict(True, f"봇 차단 챌린지 스크립트 ({marker})")
    return _NOT_BLOCKED


def _page_title(body: str) -> str:
    match = _TITLE.search(body)
    return match.group(1).strip().lower() if match else ""


def _visible_chars(body: str) -> int:
    """Approximate count of non-space characters a reader would see."""
    text = _TAG.sub(" ", _INVISIBLE.sub(" ", body))
    return sum(1 for char in text if not char.isspace())
