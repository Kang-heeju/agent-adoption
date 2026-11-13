import json
from collections.abc import Callable

import httpx2
import pytest
from anthropic import AsyncAnthropic

from agent_adoption.measure.llm import (
    AnthropicLlm,
    ImagePart,
    LlmError,
    LlmRequest,
    TextPart,
    cost_usd,
)

SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}
REQUEST = LlmRequest(
    model="claude-haiku-4-5-20251001",
    system="페이지 내용만 보고 답하세요.",
    parts=(TextPart("질문: 가격은?"), ImagePart(b"\xff\xd8jpeg")),
    schema=SCHEMA,
    max_tokens=512,
)

Handler = Callable[[httpx2.Request], httpx2.Response]


def message(text: str, stop_reason: str = "end_turn") -> dict[str, object]:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-4-5-20251001",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1_000, "output_tokens": 200},
    }


def llm_for(handler: Handler) -> AnthropicLlm:
    http_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    client = AsyncAnthropic(api_key="test-key", http_client=http_client, max_retries=0)
    return AnthropicLlm(client)


async def test_sends_a_structured_output_request_and_parses_the_json() -> None:
    sent: dict[str, object] = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.update(json.loads(request.content))
        return httpx2.Response(200, json=message('{"answer": "16,990원"}'))

    reply = await llm_for(handler).complete_json(REQUEST)

    assert reply.data == {"answer": "16,990원"}
    assert reply.usage.input_tokens == 1_000 and reply.usage.output_tokens == 200
    assert reply.usage.cost_usd == pytest.approx(1_000 * 1 / 1e6 + 200 * 5 / 1e6)
    assert sent["model"] == "claude-haiku-4-5-20251001"
    assert sent["system"] == "페이지 내용만 보고 답하세요."
    assert sent["output_config"] == {"format": {"type": "json_schema", "schema": SCHEMA}}
    content = sent["messages"][0]["content"]  # type: ignore[index]
    assert content[0] == {"type": "text", "text": "질문: 가격은?"}
    assert content[1]["type"] == "image"
    assert content[1]["source"]["media_type"] == "image/jpeg"


@pytest.mark.parametrize(
    ("body", "stop_reason", "expected"),
    [
        ("not json", "end_turn", "JSON"),
        ('{"answer": "16,9', "max_tokens", "max_tokens"),
        ("", "refusal", "refusal"),
    ],
)
async def test_unusable_replies_raise_llm_error(body: str, stop_reason: str, expected: str) -> None:
    llm = llm_for(lambda request: httpx2.Response(200, json=message(body, stop_reason)))
    with pytest.raises(LlmError, match=expected) as raised:
        await llm.complete_json(REQUEST)
    assert raised.value.usage is not None  # billed even though unusable
    assert raised.value.usage.output_tokens == 200


async def test_api_failures_raise_llm_error_without_the_key() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            401, json={"type": "error", "error": {"message": "invalid x-api-key"}}
        )

    with pytest.raises(LlmError) as raised:
        await llm_for(handler).complete_json(REQUEST)
    assert "test-key" not in str(raised.value)


def test_cost_is_unknown_for_unpriced_models() -> None:
    assert cost_usd("claude-opus-5-5", 1_000_000, 1_000_000) == pytest.approx(24.0)
    assert cost_usd("some-future-model", 10, 10) is None


def test_haiku_5_5_is_priced_for_cost_estimates() -> None:
    assert cost_usd("claude-haiku-5-5", 1_000_000, 1_000_000) == pytest.approx(0.60)
