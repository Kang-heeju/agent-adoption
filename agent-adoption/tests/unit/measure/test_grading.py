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
        ("블루투스 5.3", "Bluetooth 5.3 지원"),
        ("냉장 (종이포장)", "냉장 종이포장"),
        ("무료배송", "무료배송"),
        ("8시간", "최대 8시간 재생"),
        ("MW41545_5017880790", "모델명 MW41545_5017880790"),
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
    ],
)
def test_rejects_different_or_missing_values(expected: str, answer: str | None) -> None:
    assert not is_correct(expected, answer, FactCategory.SPEC)


def test_options_need_every_choice_in_any_order() -> None:
    assert is_correct("화이트, 블랙, 네이비", "블랙/네이비/화이트", FactCategory.OPTION)
    assert not is_correct("화이트, 블랙, 네이비", "블랙, 화이트", FactCategory.OPTION)


def test_a_bare_number_does_not_satisfy_a_unit_it_contradicts() -> None:
    assert is_correct("24,900원", "24900", FactCategory.PRICE)  # no unit given: accepted
    assert not is_correct("24,900원", "24,900달러", FactCategory.PRICE)
