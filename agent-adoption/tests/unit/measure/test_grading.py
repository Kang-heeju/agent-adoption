import pytest

from agent_adoption.measure.grading import is_correct
from agent_adoption.models import FactCategory


@pytest.mark.parametrize(
    ("expected", "answer"),
    [
        ("16,990원", "16,990원"),
        ("16,990원", "판매가는 16990원입니다."),
        ("16,990원", "₩16,990"),
        ("16,990원", "16,990 KRW"),
        ("190mL", "190 ml"),
        ("710g", "약 710 그램"),
        ("블루투스 5.3", "5.3"),  # a bare quantity answers the question asked
        ("냉장 (종이포장)", "냉장 종이포장"),
        ("무료배송", "무료배송"),
        ("8시간", "최대 8시간 재생"),
        ("MW41545_5017880790", "모델명 MW41545_5017880790"),
        ("190mL", "190mL x 24개입"),
        ("USB충전", "USB충전식"),
        ("3년", "3년입니다"),  # Korean after an unknown unit is a particle, not a unit
        ("2023년", "2023년식"),
    ],
)
def test_accepts_the_same_value_in_other_formatting(expected: str, answer: str) -> None:
    assert is_correct(expected, answer, FactCategory.SPEC)


@pytest.mark.parametrize(
    ("expected", "answer"),
    [
        ("16,990원", None),
        ("16,990원", ""),
        ("16,990원", "18,900원"),
        ("16,990원", "116,990원"),
        ("190mL", "190g"),
        ("블루투스 5.3", "블루투스 5.0"),
        ("무료배송", "배송비 3,000원"),
        ("710g", "0.71kg"),  # unit conversion is out of scope: reported as wrong
        ("블루투스 5.3", "HDMI 5.3"),  # same number, different thing
        ("블루투스 5.3", "Bluetooth 5.3 지원"),  # other spellings are graded conservatively
        ("SKU 501788079012345678", "SKU 501788079012345679"),  # beyond float precision
        ("면 100%", "폴리에스터 100%"),
        ("SW-300", "AF-300"),
        ("10W", "10Wh"),
        ("1m", "1mm"),
        ("₩24,900", "$24,900"),
    ],
)
def test_rejects_different_or_missing_values(expected: str, answer: str | None) -> None:
    assert not is_correct(expected, answer, FactCategory.SPEC)


def test_options_need_every_choice_in_any_order() -> None:
    assert is_correct("화이트, 블랙, 네이비", "블랙/네이비/화이트", FactCategory.OPTION)
    assert not is_correct("화이트, 블랙, 네이비", "블랙, 화이트", FactCategory.OPTION)
    assert is_correct("S, M, L", "L / M / S", FactCategory.OPTION)
    assert not is_correct("S, M, L", "XS, M, XL", FactCategory.OPTION)


def test_a_bare_number_does_not_satisfy_a_unit_it_contradicts() -> None:
    assert is_correct("24,900원", "24900", FactCategory.PRICE)  # no unit given: accepted
    assert not is_correct("24,900원", "24,900달러", FactCategory.PRICE)


@pytest.mark.parametrize(
    "answer",
    ["판매가 20,000원, 정가 16,990원", "16,990원 (정가 18,900원)"],
)
def test_a_price_answer_naming_another_price_too_is_wrong(answer: str) -> None:
    """Sale vs list price confusion is what the question tests; hedging is not an answer."""
    assert not is_correct("16,990원", answer, FactCategory.PRICE)


def test_other_quantities_alongside_a_non_price_value_are_fine() -> None:
    assert is_correct("10W", "출력 10W (5W 스피커 2개)", FactCategory.SPEC)
