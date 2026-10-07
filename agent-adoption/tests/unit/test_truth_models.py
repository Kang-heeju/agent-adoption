import pytest
from pydantic import ValidationError

from agent_adoption.models import Fact, FactCategory, GroundTruth


def make_fact(key: str = "sale_price", value: str = "16,990원") -> Fact:
    return Fact(
        key=key,
        label="판매가",
        value=value,
        category=FactCategory.PRICE,
        question="이 상품의 판매가는 얼마인가요?",
    )


def test_fact_defaults_to_text_and_unreviewed() -> None:
    fact = make_fact()
    assert not fact.from_image
    assert not fact.reviewed


@pytest.mark.parametrize("key", ["", "Sale Price", "가격", "a" * 65])
def test_fact_key_must_be_a_short_snake_case_id(key: str) -> None:
    with pytest.raises(ValidationError):
        make_fact(key=key)


def test_fact_value_must_not_be_empty() -> None:
    with pytest.raises(ValidationError):
        make_fact(value="")


def test_fact_keys_must_be_unique_within_a_page() -> None:
    with pytest.raises(ValidationError, match="중복"):
        GroundTruth(url="https://shop.example.com/p/1", facts=(make_fact(), make_fact()))


def test_ground_truth_round_trips_through_json() -> None:
    truth = GroundTruth(
        url="https://shop.example.com/p/1",
        facts=(make_fact(), make_fact(key="shipping_fee", value="무료배송")),
    )
    assert GroundTruth.model_validate_json(truth.model_dump_json()) == truth
