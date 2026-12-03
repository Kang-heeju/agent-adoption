from typing import Any

import pytest

from agent_adoption.compete.queries import generate_queries, identifying_tokens, names_product
from agent_adoption.config import CompeteConfig
from agent_adoption.measure.llm import LlmError, TextPart
from agent_adoption.models import Fact, FactCategory, GroundTruth

from ..measure.fakes import FakeLlm
from ..pages import URL

TRUTH = GroundTruth(
    url=URL,
    facts=(
        Fact(
            key="name",
            label="상품명",
            value="한성 GS600B 캠핑 스피커",
            category=FactCategory.NAME,
            question="이름?",
        ),
        Fact(
            key="price",
            label="판매가",
            value="59,000원",
            category=FactCategory.PRICE,
            question="가격?",
        ),
        Fact(key="bt", label="블루투스", value="5.3", category=FactCategory.SPEC, question="버전?"),
    ),
)


def reply(*texts: str, terms: str = "") -> dict[str, Any]:
    return {
        "queries": [
            {"text": text, "search_terms": terms, "rationale": "카테고리·가격대"} for text in texts
        ]
    }


async def test_generates_queries_from_the_facts_without_naming_the_product() -> None:
    llm = FakeLlm(
        lambda request: reply("5만원대 캠핑용 블루투스 스피커 추천해줘", terms=" 캠핑  스피커 ")
    )
    query_set = await generate_queries(TRUTH, llm, CompeteConfig())

    prompt = "".join(part.text for part in llm.requests[0].parts if isinstance(part, TextPart))
    assert "59,000원" in prompt and "블루투스: 5.3" in prompt
    assert llm.requests[0].model == CompeteConfig().query_model
    assert [query.text for query in query_set.queries] == [
        "5만원대 캠핑용 블루투스 스피커 추천해줘"
    ]
    assert query_set.queries[0].rationale == "카테고리·가격대"
    assert query_set.queries[0].search_text == "캠핑 스피커"
    assert query_set.url == URL and query_set.usage is not None


async def test_drops_queries_that_name_the_model_number_duplicates_and_extras() -> None:
    llm = FakeLlm(
        lambda request: reply(
            "GS600B 최저가",  # names the product
            "  캠핑   스피커  추천 ",
            "캠핑 스피커 추천",  # duplicate after whitespace cleanup
            "가성비 블루투스 스피커",
        )
    )
    query_set = await generate_queries(TRUTH, llm, CompeteConfig(queries_per_page=1))
    assert [query.text for query in query_set.queries] == ["캠핑 스피커 추천"]
    assert query_set.queries[0].search_text == "캠핑 스피커 추천"  # no terms: the question


async def test_asks_for_spare_candidates_and_says_what_not_to_write() -> None:
    """One query per page: when the one query named the model, adoption was not measured."""
    llm = FakeLlm(lambda request: reply("GS600B 스피커 추천", "5만원대 캠핑 스피커 추천해줘"))
    query_set = await generate_queries(TRUTH, llm, CompeteConfig(queries_per_page=1))
    assert [query.text for query in query_set.queries] == ["5만원대 캠핑 스피커 추천해줘"]
    prompt = "".join(part.text for part in llm.requests[0].parts if isinstance(part, TextPart))
    assert "질의 3개" in prompt and "쓰면 안 되는 표기" in prompt and "gs600b" in prompt


async def test_drops_queries_whose_search_terms_name_the_product() -> None:
    llm = FakeLlm(lambda request: reply("캠핑 스피커 추천", terms="GS600B"))
    with pytest.raises(LlmError):
        await generate_queries(TRUTH, llm, CompeteConfig())


async def test_fails_when_nothing_usable_comes_back() -> None:
    with pytest.raises(LlmError, match="쓸 수 있는 질의"):
        await generate_queries(
            TRUTH, FakeLlm(lambda request: reply("gs600b 후기")), CompeteConfig()
        )
    with pytest.raises(LlmError, match="queries 목록"):
        await generate_queries(TRUTH, FakeLlm(lambda request: {"x": 1}), CompeteConfig())


async def test_needs_facts() -> None:
    with pytest.raises(ValueError, match="정답 항목"):
        await generate_queries(GroundTruth(url=URL), FakeLlm(lambda request: {}), CompeteConfig())


def test_identifying_tokens_are_model_numbers_not_prices_or_quantities() -> None:
    tokens = identifying_tokens(TRUTH)
    assert tokens == frozenset({"gs600b"})
    specs = GroundTruth(
        url=URL,
        facts=tuple(
            Fact(key=f"s{n}", label="스펙", value=value, category=FactCategory.SPEC, question="?")
            for n, value in enumerate(
                (
                    "256GB",
                    "190mL x 24",
                    "5000mAh",
                    "SM-S921N",
                    "15.9cm",
                    "EOS 2000D",
                    "65W",
                    "200MP",
                )
            )
        ),
    )
    assert identifying_tokens(specs) == frozenset({"sm-s921n", "2000d"})  # 2000D is a model
    assert names_product("gs600b 추천", tokens)
    assert not names_product("5만원대 스피커", tokens)
