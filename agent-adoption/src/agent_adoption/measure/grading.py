"""Mechanical grading: is the agent's answer the ground-truth value?

No model judges answers (plan: 채점은 기계적으로). An answer is correct when
- it contains the expected value, ignoring spaces, case, punctuation and thousands
  separators, with numbers never matching inside longer numbers; or
- every number in the expected value appears in the answer with the same unit
  (unit spellings normalized: 원/₩/KRW, mL/밀리리터, g/그램 ...), and the words
  around the numbers agree: the answer is a bare quantity ("5.3"), the expected
  value has no words ("710g"), or the answer repeats them. An answer number
  without a unit is accepted; a different unit is not. Units are not converted.
An answer that also names a different price (원, 달러) is wrong: telling the sale
price from the list price is part of reading the page. Options (색상·사이즈 lists)
need every choice, in any order. Grading errs on the side of "wrong".
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from agent_adoption.matching import TOKEN_BREAK, TextIndex, normalize
from agent_adoption.models import FactCategory
from agent_adoption.models.truth import option_choices

_PUNCTUATION = re.compile(r"[^\w.\u2063]")
# Punctuation between two digits or two Latin letters separates tokens ("XS, M, XL").
_TOKEN_PUNCTUATION = re.compile(r"(?<=\d)[^\w.\u2063]+(?=\d)|(?<=[a-z])[^\w.\u2063]+(?=[a-z])")
_QUANTITY = re.compile(r"([₩$])?(\d+(?:\.\d+)?)([a-z가-힣%]*)")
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
    "w": ("w", "watts", "watt", "와트"),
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
_PRICE_UNITS = frozenset(_CURRENCY_SIGNS.values())


@dataclass(frozen=True)
class _Quantity:
    number: str
    unit: str | None  # canonical unit, or the raw letters after the number if unknown


def is_correct(expected: str, answer: str | None, category: FactCategory) -> bool:
    if answer is None or not answer.strip():
        return False
    if category is FactCategory.OPTION:
        choices = option_choices(expected)
        return bool(choices) and all(_matches(choice, answer) for choice in choices)
    return _matches(expected, answer)


def _matches(expected: str, answer: str) -> bool:
    wanted, given = _quantities(expected), _quantities(answer)
    if _names_another_price(wanted, given) or _changes_a_unit(wanted, given):
        return False
    if TextIndex(_loose(answer)).contains(_loose(expected)):
        return True
    if not wanted or not _words_agree(expected, answer):
        return False
    return all(any(_same(want, got) for got in given) for want in wanted)


def _same(want: _Quantity, got: _Quantity) -> bool:
    if Decimal(want.number) != Decimal(got.number):  # exact: long codes exceed float precision
        return False
    return want.unit is None or got.unit is None or want.unit == got.unit


def _names_another_price(wanted: list[_Quantity], given: list[_Quantity]) -> bool:
    price_units = {want.unit for want in wanted} & _PRICE_UNITS
    return any(
        got.unit in price_units and not any(_same(want, got) for want in wanted) for got in given
    )


def _changes_a_unit(wanted: list[_Quantity], given: list[_Quantity]) -> bool:
    """The answer has an expected number with another known unit: ₩ vs $, mL vs L.

    Unknown units are raw letters that may carry particles ("년입니다"), so they
    never conflict here; containment and _same still keep them apart.
    """
    return any(
        want.unit in _UNIT_ALIASES
        and got.unit in _UNIT_ALIASES
        and want.unit != got.unit
        and Decimal(want.number) == Decimal(got.number)
        for want in wanted
        for got in given
    )


def _words_agree(expected: str, answer: str) -> bool:
    expected_words, answer_words = _words(expected), _words(answer)
    return not expected_words or not answer_words or expected_words in answer_words


def _words(text: str) -> str:
    """The text without its quantities and punctuation: "블루투스 5.3" -> "블루투스"."""
    return _PUNCTUATION.sub("", _QUANTITY.sub("", normalize(text)))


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
        rest = letters[len(spelling) :]
        # Korean particles may follow ("원입니다"); more Latin letters make another unit.
        if letters.startswith(spelling) and not (rest and "a" <= rest[0] <= "z"):
            return unit
    return letters


def _loose(text: str) -> str:
    separated = _TOKEN_PUNCTUATION.sub(TOKEN_BREAK, normalize(text))
    return _PUNCTUATION.sub("", separated)
