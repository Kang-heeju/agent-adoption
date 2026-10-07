"""Ground truth: what a shopper would want to know about the product, with answers.

Extracted once per page by a strong model from what humans see (rendered text and
screenshot), then reviewed by a person for the evaluation set.
"""

from enum import StrEnum

from pydantic import Field, model_validator

from agent_adoption.models.base import FrozenModel
from agent_adoption.models.measurement import LlmUsage

FACT_KEY_PATTERN = r"^[a-z0-9_]{1,64}$"


class FactCategory(StrEnum):
    NAME = "name"
    PRICE = "price"
    SHIPPING = "shipping"
    OPTION = "option"
    SPEC = "spec"
    OTHER = "other"


class Fact(FrozenModel):
    """One item, e.g. key='sale_price', label='판매가', value='16,990원'.

    `value` is written as on the page, unit included, so it can be found in text.
    """

    key: str = Field(pattern=FACT_KEY_PATTERN)
    label: str = Field(min_length=1)
    value: str = Field(min_length=1)
    category: FactCategory
    question: str = Field(min_length=1)
    from_image: bool = False  # the extractor saw it only in the screenshot
    reviewed: bool = False  # checked by a person


class GroundTruth(FrozenModel):
    url: str
    facts: tuple[Fact, ...] = ()
    extractor_model: str | None = None  # None: written by a person
    usage: LlmUsage | None = None

    @property
    def fact_keys(self) -> tuple[str, ...]:
        return tuple(fact.key for fact in self.facts)

    @model_validator(mode="after")
    def _keys_are_unique(self) -> "GroundTruth":
        keys = [fact.key for fact in self.facts]
        duplicates = sorted({key for key in keys if keys.count(key) > 1})
        if duplicates:
            raise ValueError(f"정답 항목 key가 중복됩니다: {', '.join(duplicates)}")
        return self
