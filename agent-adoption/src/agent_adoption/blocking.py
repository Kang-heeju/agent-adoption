"""Decide whether a response means "this site refused the agent".

Signals, strongest first: refusal status codes, bot-mitigation headers,
challenge-page titles, and challenge script markers. Body markers are only
checked on short pages, because real product pages can mention captcha
(e.g. a login form) without blocking anyone.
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
_CHALLENGE_BODY_MARKERS = (
    "cf-chl",
    "challenge-platform",
    "_incapsula_resource",
    "px-captcha",
    "captcha-delivery",
)
_SHORT_PAGE_CHARS = 20_000
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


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
    title = _page_title(body)
    if any(marker in title for marker in _CHALLENGE_TITLES):
        return BlockVerdict(True, f"봇 차단 챌린지 페이지 (제목: {title[:60]})")
    if len(body) < _SHORT_PAGE_CHARS:
        lowered_body = body.lower()
        marker = next((m for m in _CHALLENGE_BODY_MARKERS if m in lowered_body), None)
        if marker is not None:
            return BlockVerdict(True, f"봇 차단 챌린지 스크립트 ({marker})")
    return _NOT_BLOCKED


def _page_title(body: str) -> str:
    match = _TITLE.search(body)
    return match.group(1).strip().lower() if match else ""
