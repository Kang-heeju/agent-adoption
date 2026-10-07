"""Mechanical grading: is the agent's answer the ground-truth value?

No model judges answers (plan: 채점은 기계적으로). An answer is correct when
- it contains the expected value, ignoring spaces, case, punctuation and thousands
  separators, with numbers never matching inside longer numbers; or
- every number in the expected value appears in the answer with the same unit
  (unit spellings normalized: 원/₩/KRW, mL/밀리리터, g/그램 ...). An answer number
  without a unit is accepted; a different unit is not. Units are not converted.
Options (색상·사이즈 lists) need every choice, in any order.
"""

import re
from dataclasses import dataclass

from agent_adoption.matching import TextIndex, normalize
from agent_adoption.models import FactCategory

_PUNCTUATION = re.compile(r"[^\w.]")
_QUANTITY = re.compile(r"([₩$])?(\d+(?:\.\d+)?)([a-z가-힣%]*)")
_OPTION_SEPARATORS = re.compile(r"[,/·|]")
_UNIT_ALIASES = {
    "원": ("원", "krw"),
    "달러": ("달러", "usd"),
    "ml": ("ml", "밀리리터"),
    "l": ("l", "리터"),
    "kg": ("kg", "킬로그램", "킬로"),
    "g": ("g", "그램"),
    "mm": ("mm", "밀리미터"),
    "cm": ("cm", "센티미터", "센티"),
    "m": ("m", "미터"),
    "mah": ("mah",),
    "w": ("w", "와트"),
    "v": ("v", "볼트"),
    "시간": ("시간", "hours", "hour", "hr", "h"),
    "분": ("분", "min"),
    "개": ("개", "ea", "pcs"),
    "%": ("%", "퍼센트"),
    "인치": ("인치", "inch"),
}
# Longest spelling first, so "ml" wins over "m" and "mah" over "m".
_SPELLINGS = sorted(
    ((spelling, unit) for unit, spellings in _UNIT_ALIASES.items() for spelling in spellings),
    key=lambda pair: -len(pair[0]),
)
_CURRENCY_SIGNS = {"₩": "원", "$": "달러"}


@dataclass(frozen=True)
class _Quantity:
    number: str
    unit: str | None  # canonical unit, or the raw letters after the number if unknown


def is_correct(expected: str, answer: str | None, category: FactCategory) -> bool:
    if answer is None or not answer.strip():
        return False
    if category is FactCategory.OPTION:
        choices = [part for part in _OPTION_SEPARATORS.split(expected) if part.strip()]
        return bool(choices) and all(_matches(choice, answer) for choice in choices)
    return _matches(expected, answer)


def _matches(expected: str, answer: str) -> bool:
    if TextIndex(_loose(answer)).contains(_loose(expected)):
        return True
    wanted = _quantities(expected)
    if not wanted:
        return False
    given = _quantities(answer)
    return all(any(_same(want, got) for got in given) for want in wanted)


def _same(want: _Quantity, got: _Quantity) -> bool:
    if float(want.number) != float(got.number):
        return False
    return want.unit is None or got.unit is None or want.unit == got.unit


def _quantities(text: str) -> list[_Quantity]:
    found = []
    for match in _QUANTITY.finditer(normalize(text)):
        sign, number, letters = match.groups()
        unit = _CURRENCY_SIGNS[sign] if sign and not letters else _unit(letters)
        found.append(_Quantity(number, unit))
    return found


def _unit(letters: str) -> str | None:
    if not letters:
        return None
    for spelling, unit in _SPELLINGS:
        if letters.startswith(spelling):
            return unit
    return letters


def _loose(text: str) -> str:
    return _PUNCTUATION.sub("", normalize(text))
