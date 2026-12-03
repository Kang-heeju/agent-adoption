import io
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from agent_adoption.config import MeasureConfig
from agent_adoption.measure.llm import ImagePart, LlmError, LlmRequest, TextPart
from agent_adoption.measure.truth_extraction import extract_ground_truth
from agent_adoption.models import FactCategory

from ..pages import PageBuilder
from .fakes import FakeLlm

RENDERED = "매일두유 99.9%\n판매가 16,990원\n배송비 3,000원"


def item(key: str, value: str, **overrides: Any) -> dict[str, Any]:
    return {
        "key": key,
        "label": key,
        "value": value,
        "category": "price",
        "question": f"{key}?",
        "from_image": False,
        **overrides,
    }


def screenshot(height: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1280, height), "white").save(buffer, format="JPEG")
    return buffer.getvalue()


async def extract(pages: PageBuilder, items: list[dict[str, Any]], **build: Any):  # type: ignore[no-untyped-def]
    directory, snapshot = pages.build("<html></html>", RENDERED, **build)
    llm = FakeLlm(lambda request: {"facts": items})
    truth = await extract_ground_truth(directory, snapshot, llm, MeasureConfig())
    return truth, llm.requests


async def test_sends_rendered_text_and_screenshot_tiles_to_the_strong_model(
    pages: PageBuilder,
) -> None:
    truth, requests = await extract(
        pages, [item("sale_price", "16,990원")], screenshot=screenshot(3200)
    )
    request: LlmRequest = requests[0]
    assert request.model == MeasureConfig().truth_model
    texts = [part.text for part in request.parts if isinstance(part, TextPart)]
    assert any("판매가 16,990원" in text for text in texts)
    assert sum(isinstance(part, ImagePart) for part in request.parts) == 3
    assert truth.extractor_model == MeasureConfig().truth_model
    assert truth.usage is not None and truth.usage.cost_usd == 0.001
    assert [fact.key for fact in truth.facts] == ["sale_price"]
    assert not truth.facts[0].reviewed


async def test_works_from_text_alone_without_a_screenshot(pages: PageBuilder) -> None:
    truth, requests = await extract(pages, [item("sale_price", "16,990원")])
    assert not any(isinstance(part, ImagePart) for part in requests[0].parts)
    assert len(truth.facts) == 1


async def test_cleans_keys_categories_and_empty_values(pages: PageBuilder) -> None:
    items = [
        item("Sale Price", "16,990원", category="Price"),
        item("sale_price", "3,000원", category="shipping"),
        item("배송비", "3,000원", category="delivery"),
        item("empty", "  "),
    ]
    truth, _ = await extract(pages, items)
    assert [fact.key for fact in truth.facts] == ["sale_price", "sale_price_2", "fact_3"]
    assert [fact.category for fact in truth.facts] == [
        FactCategory.PRICE,
        FactCategory.SHIPPING,
        FactCategory.OTHER,
    ]


async def test_values_that_cannot_be_graded_are_dropped(pages: PageBuilder) -> None:
    """Seen on pages analysed from the web: an answer can never contain these, so the
    item is wrong before and after whatever the page does."""
    items = [
        item("sale_price", "16,990원"),
        item("warranty", "-"),
        item("wireless", "○"),
        item(
            "notice", "소비기한이 27.07.29 이후(해당일 포함)인 상품을 순차적으로 발송해 드리며 " * 2
        ),
        item("volume", "500ml", question="용량이 500ml 맞나요?"),
    ]
    truth, _ = await extract(pages, items)
    assert [fact.key for fact in truth.facts] == ["sale_price"]


async def test_the_prompt_asks_for_the_shortest_answer(pages: PageBuilder) -> None:
    """The answer "414원" was graded wrong against "100mL 당 414원", and "3,000원"
    against "3,000원 (4만원 이상 무료)"."""
    _, requests = await extract(pages, [item("sale_price", "16,990원")])
    system = requests[0].system
    assert "가장 짧은" in system and "조건" in system and "날마다 바뀌는" in system


async def test_image_flag_is_dropped_when_the_value_is_in_the_text(pages: PageBuilder) -> None:
    items = [
        item("sale_price", "16,990원", from_image=True),
        item("output", "출력 10W", from_image=True),
    ]
    truth, _ = await extract(pages, items)
    assert [fact.from_image for fact in truth.facts] == [False, True]


async def test_page_without_a_render_cannot_have_ground_truth(pages: PageBuilder) -> None:
    directory, snapshot = pages.build("<html></html>", None)
    with pytest.raises(ValueError, match="렌더링"):
        await extract_ground_truth(directory, snapshot, FakeLlm(dict), MeasureConfig())


async def test_model_failures_propagate(pages: PageBuilder) -> None:
    directory, snapshot = pages.build("<html></html>", RENDERED)
    llm = FakeLlm(dict, fail_with=["모델 호출 실패"])
    with pytest.raises(LlmError):
        await extract_ground_truth(directory, snapshot, llm, MeasureConfig())


async def test_malformed_reply_shapes_are_an_error(pages: PageBuilder) -> None:
    directory, snapshot = pages.build("<html></html>", RENDERED)
    llm = FakeLlm(lambda request: {"facts": "not a list"})
    with pytest.raises(LlmError, match="facts"):
        await extract_ground_truth(directory, snapshot, llm, MeasureConfig())


@pytest.mark.parametrize("items", [[], [item("empty", " ")]])
async def test_no_usable_fact_is_an_extraction_failure(
    pages: PageBuilder, items: list[dict[str, Any]]
) -> None:
    directory, snapshot = pages.build("<html></html>", RENDERED)
    llm = FakeLlm(lambda request: {"facts": items})
    with pytest.raises(LlmError, match="정답 항목") as raised:
        await extract_ground_truth(directory, snapshot, llm, MeasureConfig())
    assert raised.value.usage is not None


async def test_snapshot_file_names_cannot_point_outside_the_snapshot(
    pages: PageBuilder, tmp_path: Path
) -> None:
    directory, snapshot = pages.build("<html></html>", RENDERED)
    assert snapshot.rendered is not None
    tampered = snapshot.updated(rendered=snapshot.rendered.updated(text_file="../../secret.txt"))
    with pytest.raises(ValueError, match="파일 이름"):
        await extract_ground_truth(directory, tampered, FakeLlm(dict), MeasureConfig())
