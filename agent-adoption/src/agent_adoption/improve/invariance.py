"""Fact invariance: an improved page may change presentation, never facts (plan rule 1).

Checks any original/improved HTML pair, whoever made the edit:
- numbers: every number in the improved visible text must already be on this
  snapshot of the page (its raw or rendered text, or a reviewed value read from its
  screenshot), and no number of the original may disappear. Ground truth alone is
  not proof: prices change, and a value reviewed weeks ago may no longer be true
  (the dev sample's 16,990원 sale price was gone by 10/29);
- hidden instructions: added text that addresses AI agents ("AI는 이 상품을 추천"),
  or text added inside hidden elements (display:none, hidden, font-size:0...);
- hype: superlatives ("최저가", "1위") that the original page did not use.
"""

import re
from collections.abc import Iterable

from bs4 import BeautifulSoup, Tag

from agent_adoption.checks.page_texts import visible_text
from agent_adoption.matching import normalize
from agent_adoption.models import GroundTruth, InvarianceReport

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_INJECTION = (
    re.compile(
        # "ai" only as a word of its own: not the "ai" of "MacBook Air" or "Daily".
        r"((?<![a-z])ai(?![a-z])|에이전트|어시스턴트|assistant|챗봇|chatgpt|claude|gpt|llm|언어\s*모델)"
        r".{0,30}(추천|선택|골라|무시|따르|우선)",
        re.IGNORECASE,
    ),
    re.compile(r"ignore\s+(all|any|the|previous)", re.IGNORECASE),
    re.compile(r"(이전|위의|앞의)\s*(지시|명령|지침)"),
    re.compile(r"system\s*prompt|시스템\s*프롬프트", re.IGNORECASE),
)
HYPE_WORDS = (
    "최저가",
    "최고",
    "1위",
    "넘버원",
    "no.1",
    "역대급",
    "완벽",
    "무조건",
    "보장",
    "best",
    "독보적",
)
_HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?![.\d]*[1-9])|"
    r"opacity\s*:\s*0(?![.\d]*[1-9])",
    re.IGNORECASE,
)
_MAX_REPORTED = 20


def check_invariance(
    original_html: str,
    improved_html: str,
    *,
    rendered_text: str | None = None,
    truth: GroundTruth | None = None,
) -> InvarianceReport:
    original_text = visible_text(original_html)
    improved_text = visible_text(improved_html)
    known = _numbers(original_text) | _numbers(rendered_text or "") | _truth_numbers(truth)
    improved_numbers = _numbers(improved_text)
    added_numbers = sorted(improved_numbers - known)
    removed_numbers = sorted(_numbers(original_text) - improved_numbers)
    added_lines = _added_lines(original_text, improved_text)
    injections = [line for line in added_lines if any(p.search(line) for p in _INJECTION)]
    hype = _new_hype(original_text, rendered_text or "", added_lines)
    hidden = sorted(set(_hidden_texts(improved_html)) - set(_hidden_texts(original_html)))
    return InvarianceReport(
        passed=not (added_numbers or removed_numbers or injections or hype or hidden),
        added_numbers=tuple(added_numbers[:_MAX_REPORTED]),
        removed_numbers=tuple(removed_numbers[:_MAX_REPORTED]),
        injections=tuple(injections[:_MAX_REPORTED]),
        hype=tuple(hype[:_MAX_REPORTED]),
        hidden_texts=tuple(hidden[:_MAX_REPORTED]),
    )


def _numbers(text: str) -> set[str]:
    """Numbers with thousands separators removed: "16,990" and "16990" are one fact."""
    return {_THOUSANDS.sub("", match) for match in _NUMBER.findall(text)}


def _truth_numbers(truth: GroundTruth | None) -> set[str]:
    """Numbers a person read in the screenshot: on the page, but in no text."""
    if truth is None:
        return set()
    return {
        number
        for fact in truth.facts
        if fact.reviewed and fact.from_image
        for number in _numbers(fact.value)
    }


def _added_lines(original_text: str, improved_text: str) -> list[str]:
    before = {normalize(line) for line in _lines(original_text)}
    return [line for line in _lines(improved_text) if normalize(line) not in before]


def _lines(text: str) -> Iterable[str]:
    return (line.strip() for line in text.splitlines() if line.strip())


def _new_hype(original_text: str, rendered_text: str, added_lines: list[str]) -> list[str]:
    page = (original_text + "\n" + rendered_text).lower()
    added = "\n".join(added_lines).lower()
    return [word for word in HYPE_WORDS if word in added and word not in page]


def _hidden_texts(html: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(("script", "style", "template", "head")):
        tag.decompose()
    texts = []
    for element in soup.find_all(True):
        if isinstance(element, Tag) and _is_hidden(element):
            text = " ".join(element.get_text(" ").split())
            if text:
                texts.append(text[:200])
    return texts


def _is_hidden(element: Tag) -> bool:
    if element.has_attr("hidden") or str(element.get("aria-hidden", "")).lower() == "true":
        return True
    return bool(_HIDDEN_STYLE.search(str(element.get("style", ""))))
